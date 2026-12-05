# Migration note: earlier POLO ZIPs to v0.3

POLO v0.3 is structured as a complete standalone Python project. The previous v0.1/v0.2 ZIP source files were not mounted in the active build workspace, so this release could not copy their exact file tree or verify compatibility with those exact modules.

Before replacing an existing POLO repository:

1. Keep the earlier v0.1/v0.2 ZIPs as backups.
2. Put v0.3 in a separate test repository or branch first.
3. Run the test suite and verify the local Ollama model connection.
4. Configure and test the ComfyUI workflow on the machine that will run the worker.
5. Only then decide whether to replace the prior project or port data/integrations.

The v0.3 SQLite database is separate from any earlier database schema. Character information from old versions must be exported/imported deliberately; it is not migrated automatically.
