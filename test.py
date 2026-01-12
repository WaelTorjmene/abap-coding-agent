from neo4j import GraphDatabase

url = "neo4j://127.0.0.1:7687"
driver = GraphDatabase.driver(
    #"neo4j://localhost:7687",
    url,
    auth=("neo4j", "7g8UQ0TAXKmhRFsIPgUT")
)

with driver.session() as session:
    y=session.run("""
                  CALL db.index.fulltext.queryNodes("chunkText", "READ TABLE") YIELD node, score
RETURN node.path AS path, node.headingPath AS heading, score
ORDER BY score DESC
LIMIT 10;
                  """).data()
    

print(y)

driver.close()
