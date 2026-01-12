from neo4j import GraphDatabase
from neo4j_graphrag.indexes import create_vector_index

url = "neo4j://127.0.0.1:7687"
driver = GraphDatabase.driver(
    #"neo4j://localhost:7687",
    url,
    auth=("neo4j", "7g8UQ0TAXKmhRFsIPgUT")
)

#create_vector_index(driver, "my-index", label="Chunk", embedding_property="embedding", dimensions=1536)

with driver.session() as session:
    session.run("""
    CREATE (:API {name:'BAPI_SALESORDER_CHANGE', description:'Change a sales order'})
    CREATE (:Statement {name:'COMMIT WORK', description:'Commit LUW'})
    CREATE (:Object {name:'RETURN TABLE', description:'Error/return info from BAPI'})
    """)

    
with driver.session() as session:
    session.run("""
    MATCH (a:API {name:'BAPI_SALESORDER_CHANGE'}), (b:Object {name:'RETURN TABLE)'})
    CREATE (a)-[:USES {description:'Uses for returning error info'}]->(b)

    """)

with driver.session() as session:
    session.run("""
    CREATE CONSTRAINT repo_name IF NOT EXISTS
    FOR (r:Repo) REQUIRE r.name IS UNIQUE
    """)
  
with driver.session() as session:
    session.run(  """
    CREATE CONSTRAINT doc_id IF NOT EXISTS
    FOR (d:Document) REQUIRE d.docId IS UNIQUE
    """)
  
with driver.session() as session:
    session.run(  """
    CREATE CONSTRAINT section_id IF NOT EXISTS
    FOR (s:Section) REQUIRE s.sectionId IS UNIQUE
    """)
  #
with driver.session() as session:
    session.run(  """
    CREATE CONSTRAINT chunk_id IF NOT EXISTS
    FOR (c:Chunk) REQUIRE c.chunkId IS UNIQUE
    """)
 
with driver.session() as session:
    session.run(   """
    CREATE FULLTEXT INDEX chunkText IF NOT EXISTS
    FOR (c:Chunk)
    ON EACH [c.text, c.code, c.headingPath, c.path]
    """)



def peek():
    with driver.session() as session:
        nodes = session.run("MATCH (n) RETURN n LIMIT 10").data()
        rels  = session.run("MATCH ()-[r]->() RETURN r LIMIT 10").data()
        counts = session.run("""
            MATCH (n) WITH count(n) AS nodes
            MATCH ()-[r]->() RETURN nodes, count(r) AS rels
        """).single()
    return nodes, rels, dict(counts)   

#print(peek())
driver.close()
