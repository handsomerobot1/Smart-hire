"""Train and save the resume field classifier. Used by `manage.py train_resume_model`;
also runnable directly: python -m portal.nlp.train [--data resumes.csv]"""
import argparse

from . import classifier, dataset


def run(data=None, text_column="Resume_str", label_column="Category", per_field=150, out=print):
    if data:
        texts, labels = dataset.load_csv(data, text_column, label_column)
        out(f"Loaded {len(texts)} resumes from {data}.")
    else:
        texts, labels = dataset.synthetic_resumes(per_field)
        out(f"Using {len(texts)} synthetic resumes (practice data, not real people).")
    model, metrics = classifier.train(texts, labels)
    classifier.save(model, metrics)
    classifier.reset_cache()
    out(f"Held-out accuracy {metrics['accuracy']:.1%}, macro F1 {metrics['macro_f1']:.3f} "
        f"({metrics['test_size']} test resumes, {len(metrics['classes'])} fields).")
    if not data:
        out("Note: synthetic data is easy to separate, so this number is optimistic. "
            "Train on real labelled resumes for a trustworthy score.")
    out(f"Saved to {classifier.MODEL_PATH}")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data")
    parser.add_argument("--text-column", default="Resume_str")
    parser.add_argument("--label-column", default="Category")
    parser.add_argument("--per-field", type=int, default=150)
    args = parser.parse_args()
    run(args.data, args.text_column, args.label_column, args.per_field)
