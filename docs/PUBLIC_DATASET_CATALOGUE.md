# Northstar public dataset starter catalogue

Northstar does not indiscriminately scrape or train on every dataset reachable on the internet. "Free to download" does not automatically mean public-domain, commercial-use permitted, or compatible with our training task. Every dataset entry must be checked for its dataset-specific license, attribution, privacy restrictions, provenance and task compatibility.

## Integrated starter dataset

- **UCI Banknote Authentication** — 1,372 rows; four numeric features and a binary label; CC BY 4.0. Source: https://archive.ics.uci.edu/dataset/267/banknote%2Bauthentication
- Citation: Volker Lohweg (2012), *Banknote Authentication*, UCI Machine Learning Repository, DOI: https://doi.org/10.24432/C55P57
- The current mobile trainer uses the first two numeric features and the final binary class label. It intentionally discards the other two features until the MiniLab model supports variable-width tensors.
- The app downloads the source archive directly from UCI, extracts only the expected data file, enforces archive/data size limits, and keeps the dataset in app cache. The user must confirm use rights before training.

## Approved public dataset sources to expand into

- **UCI Machine Learning Repository** — dataset-specific pages show task, features, file formats and license. Many UCI contributions are CC BY 4.0; check each individual dataset page and preserve attribution/DOI. https://archive.ics.uci.edu/datasets
- **Mozilla Common Voice** — speech datasets are generally CC0-1.0, with some domain-specific exceptions. Access/download through Mozilla Data Collective; do not mirror its datasets. Check the exact collection license and respect the no-speaker-identification restriction. https://commonvoice.mozilla.org/en/datasets
- **Google Open Images** — image classification/detection/relationship annotations; images are described as Creative Commons Attribution. Use only with per-image attribution and dataset-specific terms. https://storage.googleapis.com/openimages/web/index.html
- **Hugging Face Datasets** — broad discovery source, not a blanket license grant. Inspect each dataset card, license metadata, files, provenance, and restrictions before admitting a dataset. https://huggingface.co/docs/hub/datasets-cards

## Dataset admission policy

1. No scraping arbitrary websites or bulk-importing unreviewed datasets.
2. Store source URL, dataset name/version, creator, license identifier and URL, citation/DOI, retrieval date, checksum, preprocessing steps and allowed purposes.
3. Reject missing, custom, unclear, non-commercial, or incompatible licenses from the default training catalogue until reviewed.
4. Do not ingest personal/sensitive data, biometric identity data, or user media without explicit rights and consent review.
5. Download only the selected dataset on demand; never bundle multi-gigabyte corpora inside the APK.
6. Dataset adapters must match the task and modality. The current Rust trainer is a two-feature binary classifier—not a text, image, audio or video trainer.

## Why "all free datasets" cannot be enabled as one switch

Public repositories contain different licenses, privacy conditions, formats, duplicate records, corrupted files, unsuitable labels, and datasets far too large for ordinary phones. Northstar will build a curated, expanding catalogue rather than silently treating every public URL as approved training data.
