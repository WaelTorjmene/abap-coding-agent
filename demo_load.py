import os
import time
from neo4j import GraphDatabase
 
 
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "7g8UQ0TAXKmhRFsIPgUT")  # change if needed
 
 
def wait_for_neo4j(driver, timeout_s: int = 45) -> None:
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        try:
            with driver.session() as s:
                s.run("RETURN 1 AS ok").consume()
            return
        except Exception as e:
            last_err = e
            time.sleep(1.5)
    raise RuntimeError(f"Neo4j not reachable at {NEO4J_URI}. Last error: {last_err}")
 
 
def main() -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    wait_for_neo4j(driver)
 
    with driver.session() as session:
        # ---- schema (idempotent) ----
        session.run(
            "CREATE CONSTRAINT person_name IF NOT EXISTS "
            "FOR (p:Person) REQUIRE p.name IS UNIQUE"
        ).consume()
        session.run(
            "CREATE CONSTRAINT company_name IF NOT EXISTS "
            "FOR (c:Company) REQUIRE c.name IS UNIQUE"
        ).consume()
        session.run(
            "CREATE CONSTRAINT skill_name IF NOT EXISTS "
            "FOR (s:Skill) REQUIRE s.name IS UNIQUE"
        ).consume()
        session.run(
            "CREATE CONSTRAINT product_sku IF NOT EXISTS "
            "FOR (p:Product) REQUIRE p.sku IS UNIQUE"
        ).consume()
        session.run(
            "CREATE INDEX person_location IF NOT EXISTS "
            "FOR (p:Person) ON (p.location)"
        ).consume()
 
        # ---- demo data (safe to re-run via MERGE) ----
        session.run(
            """
            MERGE (acme:Company {name:"Acme Analytics"}) SET acme.industry="Data"
            MERGE (globex:Company {name:"Globex Corp"}) SET globex.industry="Manufacturing"
 
            MERGE (python:Skill {name:"Python"})
            MERGE (graph:Skill {name:"Graphs"})
            MERGE (ml:Skill {name:"Machine Learning"})
 
            MERGE (laptop:Product {sku:"SKU-001"}) SET laptop.name="Laptop", laptop.price=1400
            MERGE (book:Product {sku:"SKU-002"}) SET book.name="Graph Databases Book", book.price=45
 
            MERGE (alice:Person {name:"Alice"}) SET alice.location="Berlin", alice.seniority="Senior"
            MERGE (bob:Person {name:"Bob"}) SET bob.location="Munich", bob.seniority="Mid"
            MERGE (carol:Person {name:"Carol"}) SET carol.location="Hamburg", carol.seniority="Junior"
 
            MERGE (alice)-[:WORKS_AT {since:2022}]->(acme)
            MERGE (bob)-[:WORKS_AT {since:2023}]->(acme)
            MERGE (carol)-[:WORKS_AT {since:2024}]->(globex)
 
            MERGE (alice)-[:KNOWS {since:2020}]->(bob)
            MERGE (bob)-[:KNOWS {since:2021}]->(carol)
 
            MERGE (alice)-[:HAS_SKILL {level:4}]->(python)
            MERGE (alice)-[:HAS_SKILL {level:3}]->(graph)
            MERGE (bob)-[:HAS_SKILL {level:4}]->(python)
            MERGE (bob)-[:HAS_SKILL {level:2}]->(ml)
            MERGE (carol)-[:HAS_SKILL {level:2}]->(python)
 
            MERGE (alice)-[:BOUGHT {on:date("2025-11-02")}]->(book)
            MERGE (bob)-[:BOUGHT {on:date("2025-12-10")}]->(laptop)
            """
        ).consume()
 
        # ---- quick "peek inside" checks ----
        counts = session.run(
            """
            MATCH (n) WITH count(n) AS nodes
            MATCH ()-[r]->() RETURN nodes, count(r) AS rels
            """
        ).single()
 
        print(f"Loaded demo data into {NEO4J_URI}")
        print(f"Counts: nodes={counts['nodes']}, rels={counts['rels']}\n")
 
        print("People:")
        for r in session.run(
            """
            MATCH (p:Person)
            RETURN p.name AS name, p.location AS location, p.seniority AS seniority
            ORDER BY name
            """
        ):
            print(" -", dict(r))
        print()
 
        print("Employment:")
        for r in session.run(
            """
            MATCH (p:Person)-[w:WORKS_AT]->(c:Company)
            RETURN p.name AS person, c.name AS company, w.since AS since
            ORDER BY since
            """
        ):
            print(" -", dict(r))
        print()
 
        print("Skills (top first):")
        for r in session.run(
            """
            MATCH (p:Person)-[hs:HAS_SKILL]->(s:Skill)
            RETURN p.name AS person, s.name AS skill, hs.level AS level
            ORDER BY person, level DESC
            """
        ):
            print(" -", dict(r))
        print()
 
        print("Try these in Neo4j Browser (http://localhost:7474):")
        print("  MATCH (n) RETURN n LIMIT 25;")
        print("  MATCH p=()-->() RETURN p LIMIT 50;")
        print("  MATCH (n) RETURN labels(n) AS labels, count(*) AS cnt ORDER BY cnt DESC;")
 
    driver.close()
 
 
if __name__ == "__main__":
    main()