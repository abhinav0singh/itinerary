# models/

Model files are not committed (V4: they live in S3 under `models/<version>/`, pinned by the
Lambda's MODEL_VERSION). Rebuild them with the pipeline in `docs/model_artifact.md`, or take
the current build from the project's shared folder (`shared/fare-data/models/`).
