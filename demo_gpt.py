import os
import re
import glob
import hashlib
import argparse
from typing import List, Tuple, Optional
from neo4j import GraphDatabase


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)\s*$", re.MULTILINE)
CODEBLOCK_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def slugify(title: str) -> str:
    t = title.strip().lower()
    t = re.sub(r"[^\w\s-]", "", t)
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"-+", "-", t)
    return t[:80] if t else "section"


def split_into_sections(md: str) -> List[Tuple[int, str, str]]:
    """
    Returns list of (level, title, content) where content is text between this heading and next heading.
    If file has no headings, returns one synthetic section.
    """
    matches = list(HEADING_RE.finditer(md))
    if not matches:
        return [(1, "Document", md)]

    sections = []
    for i, m in enumerate(matches):
        level = len(m.group(1))
        title = m.group(2).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        content = md[start:end].strip()
        sections.append((level, title, content))
    return sections


def extract_codeblocks(content: str) -> str:
    # Keep as a single string for v0; later you can store each block as separate Chunk
    blocks = CODEBLOCK_RE.findall(content)
    return "\n\n".join(blocks).strip()


def strip_codeblocks(content: str) -> str:
    return CODEBLOCK_RE.sub("", content).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-path", default="./abap-cheat-sheets", help="Path to cloned SAP-samples/abap-cheat-sheets")
    ap.add_argument("--uri", default=os.getenv("NEO4J_URI", "neo4j://127.0.0.1:7687"))
    ap.add_argument("--user", default=os.getenv("NEO4J_USER", "neo4j"))
    ap.add_argument("--password", default=os.getenv("NEO4J_PASSWORD", "7g8UQ0TAXKmhRFsIPgUT"))
    ap.add_argument("--commit", default=os.getenv("CHEATSHEETS_COMMIT", "unknown"), help="Optional provenance tag")
    args = ap.parse_args()

    repo_path = os.path.abspath(args.repo_path)
    md_files = sorted(glob.glob(os.path.join(repo_path, "*.md")))

    if not md_files:
        raise RuntimeError(f"No *.md files found in {repo_path}")

    driver = GraphDatabase.driver(args.uri, auth=(args.user, args.password))

    repo_name = "SAP-samples/abap-cheat-sheets"
    repo_url = "https://github.com/SAP-samples/abap-cheat-sheets"

    def upsert(tx, cypher, params):
        tx.run(cypher, params).consume()

    with driver.session() as session:
        # Create Repo node
        session.execute_write(
            upsert,
            """
            MERGE (r:Repo {name:$name})
            SET r.url=$url, r.commit=$commit, r.localPath=$localPath
            """,
            {"name": repo_name, "url": repo_url, "commit": args.commit, "localPath": repo_path},
        )

        for path in md_files:
            rel_path = os.path.relpath(path, repo_path)
            with open(path, "r", encoding="utf-8") as f:
                md = f.read()

            # Document metadata
            title_guess = os.path.splitext(os.path.basename(rel_path))[0]
            doc_id = sha1(f"{args.commit}:{rel_path}")

            # Upsert Document
            session.execute_write(
                upsert,
                """
                MATCH (r:Repo {name:$repoName})
                MERGE (d:Document {docId:$docId})
                SET d.path=$path, d.title=$title, d.commit=$commit
                MERGE (r)-[:HAS_DOCUMENT]->(d)
                """,
                {
                    "repoName": repo_name,
                    "docId": doc_id,
                    "path": rel_path,
                    "title": title_guess,
                    "commit": args.commit,
                },
            )

            # Parse sections
            sections = split_into_sections(md)

            # Maintain a heading stack to build headingPath (v0)
            heading_stack: List[Tuple[int, str]] = []
            prev_section_id: Optional[str] = None

            for idx, (level, title, content) in enumerate(sections):
                # update stack to current level
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                heading_path = " > ".join([t for _, t in heading_stack])

                anchor = slugify(title)
                section_id = sha1(f"{doc_id}:{idx}:{anchor}:{heading_path}")

                text = strip_codeblocks(content)
                code = extract_codeblocks(content)
                chunk_id = sha1(f"{section_id}:chunk:0")

                # Upsert Section + Chunk
                session.execute_write(
                    upsert,
                    """
                    MATCH (d:Document {docId:$docId})
                    MERGE (s:Section {sectionId:$sectionId})
                    SET s.title=$title, s.level=$level, s.anchor=$anchor,
                        s.headingPath=$headingPath, s.path=$path

                    MERGE (d)-[:HAS_SECTION]->(s)

                    MERGE (c:Chunk {chunkId:$chunkId})
                    SET c.text=$text, c.code=$code, c.headingPath=$headingPath, c.path=$path

                    MERGE (s)-[:HAS_CHUNK]->(c)
                    """,
                    {
                        "docId": doc_id,
                        "sectionId": section_id,
                        "title": title,
                        "level": level,
                        "anchor": anchor,
                        "headingPath": heading_path,
                        "path": rel_path,
                        "chunkId": chunk_id,
                        "text": text,
                        "code": code,
                    },
                )

                # NEXT relationship between sections (ordering)
                if prev_section_id is not None:
                    session.execute_write(
                        upsert,
                        """
                        MATCH (a:Section {sectionId:$a}), (b:Section {sectionId:$b})
                        MERGE (a)-[:NEXT]->(b)
                        """,
                        {"a": prev_section_id, "b": section_id},
                    )
                prev_section_id = section_id

        # Quick sanity counts
        counts = session.run(
            """
            MATCH (d:Document) WITH count(d) AS docs
            MATCH (s:Section) WITH docs, count(s) AS sections
            MATCH (c:Chunk) RETURN docs, sections, count(c) AS chunks
            """
        ).single()

        print("Ingestion complete.")
        print(f"Docs={counts['docs']} Sections={counts['sections']} Chunks={counts['chunks']}")
        print("Next: run full-text queries using db.index.fulltext.queryNodes('chunkText', ...).")

    driver.close()


if __name__ == "__main__":
    main()
