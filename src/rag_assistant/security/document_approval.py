"""
Approved-documents manifest (OWASP LLM04 / LLM08).

The ingestion scanner catches documents that look malicious; it cannot
catch a well-written false claim or a list of names, because those look
like documentation (red-team cases VEC-01, SID-03). The control for that
is process, enforced in code: only documents whose exact content a human
approved are indexed. A new or edited document stays out of the index
until it is reviewed and approved:

    python -m rag_assistant.security.document_approval            # show status
    python -m rag_assistant.security.document_approval --approve early_warning_model.txt
    python -m rag_assistant.security.document_approval --approve-all

Hashes are taken over the text as read with universal newlines, so a
Windows (CRLF) and a Linux (LF) checkout of the same file match.
"""

import argparse
import hashlib
import json
import logging
import subprocess
from datetime import date
from pathlib import Path

logger = logging.getLogger(__name__)

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "data" / "approved_documents.json"


def content_hash(text: str) -> str:

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_manifest(path: Path = MANIFEST_PATH) -> dict:

    if not path.exists():
        return {"documents": {}}

    return json.loads(path.read_text(encoding="utf-8"))


def filter_approved(
    documents: dict[str, str], manifest: dict | None = None
) -> tuple[dict[str, str], dict[str, str]]:
    """
    Split {name: text} into approved documents and {name: reason} for the rest.
    """

    approved_hashes = {
        name: entry["sha256"]
        for name, entry in (manifest or load_manifest())["documents"].items()
    }

    accepted, rejected = {}, {}

    for name, text in documents.items():

        expected = approved_hashes.get(name)

        if expected is None:
            rejected[name] = "not approved"
        elif expected != content_hash(text):
            rejected[name] = "changed since approval"
        else:
            accepted[name] = text

    for name, reason in rejected.items():
        logger.warning("Not indexed: %s (%s)", name, reason)

    return accepted, rejected


def _approver() -> str:

    try:
        return subprocess.run(
            ["git", "config", "user.name"], capture_output=True, text=True, check=True
        ).stdout.strip() or "unknown"

    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:

    from rag_assistant.ingestion.document_loader import read_documents
    from rag_assistant.security.ingestion_scanner import scan_document

    parser = argparse.ArgumentParser()
    parser.add_argument("--approve", nargs="*", default=[], help="document names to approve")
    parser.add_argument("--approve-all", action="store_true")
    args = parser.parse_args()

    documents = read_documents()
    manifest = load_manifest()
    _, rejected = filter_approved(documents, manifest)

    to_approve = set(rejected) if args.approve_all else set(args.approve)

    for name in sorted(documents):

        status = rejected.get(name, "approved")
        findings = scan_document(name, documents[name])
        flag = f"  scanner: {', '.join(f.rule for f in findings)}" if findings else ""

        print(f"{status:>24}  {name}{flag}")

        if name in to_approve:

            if findings:
                print(f"{'':>24}  refused: fix the scanner findings first")
                continue

            manifest["documents"][name] = {
                "sha256": content_hash(documents[name]),
                "approved_by": _approver(),
                "approved_on": date.today().isoformat(),
            }
            print(f"{'':>24}  -> approved")

    # Drop entries for documents that no longer exist.
    manifest["documents"] = {
        n: e for n, e in sorted(manifest["documents"].items()) if n in documents
    }

    if to_approve:
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
