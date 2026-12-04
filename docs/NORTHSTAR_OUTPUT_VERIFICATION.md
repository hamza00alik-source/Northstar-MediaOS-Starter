# Verified generation output artifacts

The adapter protocol's completion receipt is metadata supplied by a worker. It is not proof that the output file exists or matches the claimed digest.

Before a shot job may be marked successful, the application must call `verify_output_artifact(artifact_root, output_path, receipt)`. This function:

1. validates the receipt schema and fields;
2. canonicalizes the artifact root and output path;
3. rejects paths outside the configured artifact directory (including symlinks resolving outside it);
4. requires a regular file;
5. reads the actual file bytes;
6. compares actual byte length and SHA-256 with the receipt.

It returns a `VerifiedArtifact` containing the canonical path, digest and byte count. The caller should persist that verified receipt and only then transition the job to Succeeded.

This check does not execute a model and does not prove that a file contains valid playable video. A future media probe must independently validate container, codec, dimensions, frame rate and duration. The output directory should be private to the worker and not writable by untrusted processes while verification is in progress.
