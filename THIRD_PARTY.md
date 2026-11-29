# Third-party components

GomAutoOntology is an independent integration experiment. It is not an NVIDIA product or an NVIDIA-endorsed distribution.

- **NVIDIA Auto Ontology** — https://github.com/NVIDIA/auto-ontology. Upstream source is Apache-2.0. Copyright (c) 2024–2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved. NVIDIA's container contents and notices remain in the images. This repository builds from a pinned official image and applies the two compatibility changes in `docker/enable-openai.py`; it does not copy or rename NVIDIA's product.
- **NVIDIA NeMo Retriever** — https://github.com/NVIDIA/NeMo-Retriever. The backend image includes it; the local patch adjusts only its OpenAI embedding request fields. Its upstream copyright and license notices are retained.
- **PostgreSQL** — https://www.postgresql.org/about/licence/.
- **pgvector** — https://github.com/pgvector/pgvector. PostgreSQL License; container pinned by digest in Compose.
- **OpenAI** — https://developers.openai.com/api/docs. An optional API provider; no provider credentials or subscription authentication material are included.

Container use remains subject to the licenses and terms shipped with those components. No model weights are redistributed by this repository. Apache AGE is an optional future choice, not a current dependency.
