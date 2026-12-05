# Runtime data directory

This directory is kept as an empty application-data location in the source
package. POLO creates its SQLite database at the path configured by
`POLO_DATABASE_PATH` (the Render blueprint currently uses `/tmp/polo.sqlite3`).

Do not commit a live database, user records, generated content, or secrets to
GitHub. For production persistence, attach suitable persistent storage and set
`POLO_DATABASE_PATH` to a location on that storage. Temporary filesystem paths
such as `/tmp` may be cleared when the service is restarted or redeployed.
