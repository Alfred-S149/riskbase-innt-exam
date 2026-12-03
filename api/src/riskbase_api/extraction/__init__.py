"""The AI engine: template → structured extraction → verification → assessment.

Everything here is independent of HTTP and the database; I/O comes in through the
clients and repository passed to the pipeline.
"""
