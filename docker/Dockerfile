FROM nvcr.io/nvidia/auto-ontology:1.1.0@sha256:d6d50ee5fb3617dce218ea9706e737c181e3eb6afcaf15cd954364a341aef57b
USER root
COPY enable-openai.py /tmp/gom-enable-openai.py
RUN python /tmp/gom-enable-openai.py && rm /tmp/gom-enable-openai.py
USER auto_ontology
