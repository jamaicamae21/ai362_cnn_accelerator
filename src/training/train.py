
import copy

import torch
import torch.nn as nn

from sklearn.metrics import balanced_accuracy_score, f1_score


def run_epoch(model, loader, criterion, device, optimizer=None):
    training = optimizer is not None
    model.train(training)

    total_loss = 0.0
    all_labels = []
    all_predictions = []

    for images, labels in loader:
        images = images.to(device)
        labels = labels.to(device)

        if training:
            optimizer.zero_grad()

        with torch.set_grad_enabled(training):
            logits = model(images)
            loss = criterion(logits, labels)

            if training:
                loss.backward()
                optimizer.step()

        total_loss += loss.item() * images.size(0)

        predictions = logits.argmax(dim=1)

        all_labels.extend(labels.cpu().tolist())
        all_predictions.extend(predictions.cpu().tolist())

    return {
        "loss": total_loss / len(loader.dataset),
        "balanced_accuracy": balanced_accuracy_score(
            all_labels, all_predictions
        ),
        "macro_f1": f1_score(
            all_labels,
            all_predictions,
            average="macro",
            zero_division=0,
        ),
    }


def train_model(
    model,
    train_loader,
    valid_loader,
    criterion,
    optimizer,
    device,
    epochs=20,
    patience=5,
):
    best_score = -1.0
    best_state = None
    history = []
    stale_epochs = 0

    for epoch in range(1, epochs + 1):
        train_metrics = run_epoch(
            model, train_loader, criterion, device, optimizer
        )

        valid_metrics = run_epoch(
            model, valid_loader, criterion, device
        )

        history.append({
            "epoch": epoch,
            **{f"train_{k}": v for k, v in train_metrics.items()},
            **{f"valid_{k}": v for k, v in valid_metrics.items()},
        })

        print(
            f"Epoch {epoch:02d} | "
            f"Train loss: {train_metrics['loss']:.4f} | "
            f"Valid loss: {valid_metrics['loss']:.4f} | "
            f"Valid balanced acc: "
            f"{valid_metrics['balanced_accuracy']:.4f} | "
            f"Valid macro F1: {valid_metrics['macro_f1']:.4f}"
        )

        score = valid_metrics["balanced_accuracy"]

        if score > best_score:
            best_score = score
            best_state = copy.deepcopy(model.state_dict())
            stale_epochs = 0
        else:
            stale_epochs += 1

        if stale_epochs >= patience:
            print(f"Early stopping at epoch {epoch}")
            break

    model.load_state_dict(best_state)

    return model, history
