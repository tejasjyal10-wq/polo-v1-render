# Generated outputs directory

This directory is intentionally empty in the deployment package. POLO writes
rendered outputs to the path configured by `POLO_VIDEO_OUTPUT_DIR` (the Render
blueprint currently uses `/tmp/outputs`).

Generated videos are runtime artifacts, not source files. Temporary filesystem
paths may be cleared when the service is restarted or redeployed. Use durable
storage or an external object store before relying on this path for long-term
video retention.
