"""Graph loader: projection (pure), checksum, Neo4j schema and loading.

Only this package writes to Neo4j (ADR-0004 §13).
"""

#: Version of the projection and loading logic. Part of the build ID
#: (graph version = manifest ID + loader version, ADR-0001 §6). Bump it whenever
#: the projection or the loading procedure changes.
LOADER_VERSION = "0.1.0"
