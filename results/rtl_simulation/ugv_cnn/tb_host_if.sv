`timescale 1ns / 1ps

// Self-checking bench for host_if: the board host's command words in, every output word checked.
//
// Checking pattern is golden -> tb. verif/gen_host_if.py turns every accel_golden case into the
// words fpga/xem7320/board/host_stream.py sends the board, and writes, with
// <tag> = hif_<ROWS>x<COLS>_a<ADDR_WIDTH>_m<M0_WIDTH>:
//   <tag>_in.hex   word count, then the command words
//   <tag>_exp.hex  word count, then {care, word} per output word (care 0: block padding, unchecked)
// The bench drives the in stream with random idle cycles and the out stream with random ready
// stalls, and answers the memory port from a behavioral memory with random request stalls and
// random read latency (+seed=<n>); +tag=<name> reads <name>_in.hex / _exp.hex instead (a recording from
// lenet_board.py --record). It checks:
//   - every output word with care set matches, and exactly the expected number arrive;
//   - no scratchpad load and no START reaches accel_top while it is busy;
//   - at the end, o_done is set and o_busy is low;
//   - after a reset, each bad header in BAD_HDRS sets o_halted, and o_in_ready then stays low.
// Prints "PASS <ROWS>x<COLS>" or "FAIL <ROWS>x<COLS>" with the first mismatch's output index
// (verif/gen_host_if.py's _cases.txt maps it to a case).
//
// vvp runs from build/, so the file names are relative to build/. Inputs are driven on negedge.
module tb_host_if #(
    parameter int ROWS         = 4,
    parameter int COLS         = 4,
    parameter int ADDR_WIDTH   = 10,
    parameter int OUT_PORTS    = ROWS,
    parameter int M0_WIDTH     = 16,
    parameter int MEM_AW       = 16,
    parameter int MEM_INFLIGHT = 4,
    // Memory address whose STAMP pair (busy, then active at +1) the bench checks against its own
    // counters; gen_host_if.py stamps there. A host recording sets it to its first stamp address.
    parameter int STAMP_ADDR   = 'hd000
);
    localparam int MAX_WORDS = 1 << 20;
    localparam int TIMEOUT = 200_000;  // cycles with no word moved (a START stall is shorter)
    localparam int N_BAD = 6;
    // NOP with a nonzero arg, ops 15 and 10 (above STAMP), WR_REG field 15, LOAD and LOAD_M
    // region 5.
    localparam logic [N_BAD*32-1:0] BAD_HDRS = {
        32'h7500_0001, 32'ha000_0000, 32'h2500_0001, 32'h1000_000f, 32'hf000_0000, 32'h0000_0001
    };

    logic              clk = 1'b0;
    logic              nrst;
    logic              in_valid;
    logic [      31:0] in_data;
    logic              in_ready;
    logic              out_valid;
    logic [      31:0] out_data;
    logic              out_ready;
    logic              busy;
    logic              done;
    logic              halted;
    logic              active;
    logic              mem_ready;
    logic              mem_rsp_valid = 1'b0;
    logic [      31:0] mem_rsp_data = '0;
    logic              mem_req_valid;
    logic              mem_req_we;
    logic [MEM_AW-1:0] mem_req_addr;
    logic [      31:0] mem_req_wdata;

    host_if #(
        .ROWS        (ROWS),
        .COLS        (COLS),
        .ADDR_WIDTH  (ADDR_WIDTH),
        .OUT_PORTS   (OUT_PORTS),
        .M0_WIDTH    (M0_WIDTH),
        .MEM_AW      (MEM_AW),
        .MEM_INFLIGHT(MEM_INFLIGHT)
    ) uut (
        .clk            (clk),
        .nrst           (nrst),
        .i_in_valid     (in_valid),
        .i_in_data      (in_data),
        .o_in_ready     (in_ready),
        .o_out_valid    (out_valid),
        .o_out_data     (out_data),
        .i_out_ready    (out_ready),
        .o_mem_req_valid(mem_req_valid),
        .o_mem_req_we   (mem_req_we),
        .o_mem_req_addr (mem_req_addr),
        .o_mem_req_wdata(mem_req_wdata),
        .i_mem_req_ready(mem_ready),
        .i_mem_rsp_valid(mem_rsp_valid),
        .i_mem_rsp_data (mem_rsp_data),
        .o_busy         (busy),
        .o_done         (done),
        .o_halted       (halted),
        .o_active       (active),
        .o_busy_cycles  (),
        .o_active_cycles()
    );

    localparam int CLK_PRD = 10;
    always #(CLK_PRD / 2) clk = ~clk;

    logic  [      31:0] in_mem                   [MAX_WORDS];
    logic  [      32:0] exp_mem                  [MAX_WORDS];
    int                 n_in;
    int                 n_exp;
    int                 n_out = 0;
    int                 errors = 0;
    int                 first_bad = -1;
    int                 seed = 1;
    bit                 receiving = 1'b0;
    string              tag;
    logic  [      31:0] memory                   [1<<MEM_AW];
    logic  [MEM_AW-1:0] rsp_addr_q               [MAX_WORDS];
    int                 rsp_due_q                [MAX_WORDS];
    int                 rsp_wptr = 0;
    int                 rsp_rptr = 0;
    int                 mem_cycle = 0;
    logic  [      31:0] bench_busy_cycles = '0;
    logic  [      31:0] bench_active_cycles = '0;

    // Memory: random request stalls; each read is answered in request order, 1..8 cycles after
    // its request at the earliest. Data is read when the response leaves; host_if never writes an
    // address while a read of it is outstanding. Contents persist through do_reset.
    always @(negedge clk) mem_ready <= ($urandom % 3 != 0);
    always @(posedge clk) begin
        if (!nrst) begin
            bench_busy_cycles   <= '0;
            bench_active_cycles <= '0;
        end else begin
            if (mem_req_valid && mem_ready && mem_req_we && mem_req_addr == MEM_AW'(STAMP_ADDR) &&
                mem_req_wdata !== bench_busy_cycles) begin
                $display("FAIL %0dx%0d: STAMP busy word %08x, want %08x", ROWS, COLS,
                         mem_req_wdata, bench_busy_cycles);
                errors++;
            end
            if (mem_req_valid && mem_ready && mem_req_we &&
                mem_req_addr == MEM_AW'(STAMP_ADDR + 1) &&
                mem_req_wdata !== bench_active_cycles) begin
                $display("FAIL %0dx%0d: STAMP active word %08x, want %08x", ROWS, COLS,
                         mem_req_wdata, bench_active_cycles);
                errors++;
            end
            if (busy) bench_busy_cycles <= bench_busy_cycles + 1'b1;
            if (active) bench_active_cycles <= bench_active_cycles + 1'b1;
        end
        mem_cycle++;
        mem_rsp_valid <= 1'b0;
        if (rsp_rptr < rsp_wptr && rsp_due_q[rsp_rptr] <= mem_cycle) begin
            mem_rsp_valid <= 1'b1;
            mem_rsp_data  <= memory[rsp_addr_q[rsp_rptr]];
            rsp_rptr++;
        end
        if (nrst && mem_req_valid && mem_ready) begin
            if (mem_req_we) begin
                memory[mem_req_addr] = mem_req_wdata;
            end else begin
                rsp_addr_q[rsp_wptr] = mem_req_addr;
                rsp_due_q[rsp_wptr]  = mem_cycle + 1 + ($urandom % 8);
                rsp_wptr++;
            end
        end
    end

    // host_if's promise to accel_top: nothing loads or starts while a layer runs.
    always @(posedge clk) begin
        if (nrst && busy && (uut.load_wr || uut.start)) begin
            $display("FAIL %0dx%0d: load or start while busy at %0t", ROWS, COLS, $time);
            errors++;
        end
    end

    // Out stream: random ready stalls; every word that moves is checked against exp_mem.
    always @(negedge clk) out_ready <= receiving && ($urandom % 3 != 0);
    always @(posedge clk) begin
        if (receiving && out_valid && out_ready) begin
            if (n_out >= n_exp) begin
                if (errors == 0) $display("FAIL %0dx%0d: extra output word %0d", ROWS, COLS, n_out);
                errors++;
            end else if (exp_mem[n_out+1][32] && out_data !== exp_mem[n_out+1][31:0]) begin
                if (first_bad < 0) begin
                    first_bad = n_out;
                    $display("FAIL %0dx%0d: output word %0d is %08x, want %08x", ROWS, COLS, n_out,
                             out_data, exp_mem[n_out+1][31:0]);
                end
                errors++;
            end
            n_out++;
        end
    end

    task automatic do_reset();
        nrst      = 1'b0;
        in_valid  = 1'b0;
        in_data   = '0;
        mem_ready = 1'b0;
        rsp_rptr  = rsp_wptr;  // responses still owed to the host_if being reset are dropped
        repeat (3) @(negedge clk);
        nrst = 1'b1;
        @(negedge clk);
    endtask

    // Present one word on the in stream and wait for the posedge that takes it.
    task automatic send(input logic [31:0] w);
        while ($urandom % 4 == 0) begin
            in_valid = 1'b0;
            @(negedge clk);
        end
        in_valid = 1'b1;
        in_data  = w;
        @(posedge clk);
        while (!in_ready) @(posedge clk);
        @(negedge clk);
        in_valid = 1'b0;
    endtask

    // Watchdog: a host_if that moves no word in either stream for TIMEOUT cycles ends the run.
    int cycles = 0;
    int idle = 0;
    always @(posedge clk) begin
        cycles++;
        idle = (in_valid && in_ready) || (out_valid && out_ready) ? 0 : idle + 1;
        if (idle == TIMEOUT) begin
            $display("FAIL %0dx%0d: no progress for %0d cycles, %0d of %0d output words arrived",
                     ROWS, COLS, TIMEOUT, n_out, n_exp);
            $display("FAIL %0dx%0d: %0d errors, first bad output word %0d", ROWS, COLS, errors + 1,
                     first_bad);
            $finish;
        end
    end

    initial begin
        if ($value$plusargs("seed=%d", seed)) begin
        end
        seed = $urandom(seed);
        if (!$value$plusargs("tag=%s", tag)) begin
            tag = $sformatf("hif_%0dx%0d_a%0d_m%0d", ROWS, COLS, ADDR_WIDTH, M0_WIDTH);
        end
        $readmemh({tag, "_in.hex"}, in_mem);
        $readmemh({tag, "_exp.hex"}, exp_mem);
        n_in  = in_mem[0];
        n_exp = int'(exp_mem[0][31:0]);
        if (n_in === 'x || n_in == 0) $fatal(1, "tb_host_if: no vectors in %s_in.hex", tag);

        out_ready = 1'b0;
        do_reset();
        receiving = 1'b1;
        for (int i = 1; i <= n_in; i++) send(in_mem[i]);
        while (n_out < n_exp) @(negedge clk);
        repeat (20) @(negedge clk);  // a word past the end would arrive here
        receiving = 1'b0;
        if (n_out != n_exp) begin
            $display("FAIL %0dx%0d: %0d of %0d output words arrived", ROWS, COLS, n_out, n_exp);
            errors++;
        end
        if (!done || busy) begin
            $display("FAIL %0dx%0d: at the end done=%b busy=%b", ROWS, COLS, done, busy);
            errors++;
        end

        // Bad headers: each one halts, and input stays refused.
        for (int b = 0; b < N_BAD; b++) begin
            do_reset();
            send(32'h0);  // a NOP must not halt
            if (halted) begin
                $display("FAIL %0dx%0d: NOP halted", ROWS, COLS);
                errors++;
            end
            send(BAD_HDRS[b*32+:32]);
            in_valid = 1'b1;
            in_data  = 32'h0;
            repeat (5) begin
                @(negedge clk);
                if (!halted || in_ready) begin
                    $display("FAIL %0dx%0d: after header %08x halted=%b in_ready=%b", ROWS, COLS,
                             BAD_HDRS[b*32+:32], halted, in_ready);
                    errors++;
                end
            end
            in_valid = 1'b0;
        end

        if (errors == 0)
            $display(
                "PASS %0dx%0d: %0d in words, %0d out words, %0d cycles",
                ROWS,
                COLS,
                n_in,
                n_exp,
                cycles
            );
        else
            $display(
                "FAIL %0dx%0d: %0d errors, first bad output word %0d", ROWS, COLS, errors, first_bad
            );
        $finish;
    end
endmodule
