"""Verify OEM catalog evidence against fixed UAZ manual editions using Poppler."""
import hashlib
import json
import subprocess

import requests

BASE = "https://www.uaz.ru/data/uploads/uaz/originals/"
PINS = {
    "manual-profi-2025": ("e9fad977150689d4480ab8581b1ae9202980136117f4dd7055760b34b590ceaf",
                          "2025-09-22", ["236022", "236324"]),
    "patriot-pickup-2026": ("19b7ce8f3aad006d4c107fd2420c06d0c0ad77e84963feab756b4b08fee88a5f",
                            "2026-07-22", ["3163", "23632"]),
    "manual-profi-vans-2025": ("2fde79a73c2d07cec3aa275a78f48a17985346841be0a5d9a82626b98145e30d",
                               "2025-05-15", []),
}


def inspect(name, pdf):
    digest, edition, models = PINS[name]
    if hashlib.sha256(pdf).hexdigest() != digest:
        raise ValueError("Document revision changed")
    pages = subprocess.check_output(["pdftotext", "-layout", "-", "-"], input=pdf).decode().split("\f")
    doc = dict(url=BASE + name + ".pdf", sha256=digest, bytes=len(pdf), edition=edition,
               evidence="catalog_compatible", confidence="manual transcription",
               rights="review before dataset reuse", model_indices=models)
    if models:
        for page, required in [(5, ["модельный год", "код сборочного завода"]),
                               (9, ["ЗМЗ-409051", "2693", "235,4", "110", "149,6"]),
                               (10, ["пятиступенчатая"] + ["УАЗ-" + model for model in models])]:
            if not all(value in pages[page-1] for value in required):
                raise ValueError(f"Review {name} p.{page}")
        doc["pages"] = {5: dict(vis_components=["model_year", "assembly_plant", "serial"]),
                        9: dict(engine="ЗМЗ-409051", displacement_cc=2693, power_kw=110,
                                torque_nm=235.4), 10: dict(transmission="manual", speeds=5)}
    elif "236020-3902022-21" not in pages[0]:
        raise ValueError("Unexpected supplement")
    return doc


if __name__ == "__main__":
    docs = []
    for name in PINS:
        response = requests.get(BASE + name + ".pdf", timeout=60)
        response.raise_for_status()
        docs.append(inspect(name, response.content))
    print(json.dumps(docs, indent=2, ensure_ascii=False))
