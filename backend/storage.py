import json
import secrets
import datetime

import pandas as pd
from PIL import Image

from backend.config import (
    PROPERTIES_FILE,
    PROPERTY_COLUMNS,
    PROPERTY_STATUSES,
    UPLOAD_ROOT,
)


def _write_properties(records):
    PROPERTIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROPERTIES_FILE.write_text(json.dumps(records, indent=2))


def load_properties():
    if not PROPERTIES_FILE.exists():
        PROPERTIES_FILE.parent.mkdir(parents=True, exist_ok=True)
        PROPERTIES_FILE.write_text("[]")
    records = json.loads(PROPERTIES_FILE.read_text())
    return pd.DataFrame(records, columns=PROPERTY_COLUMNS)


def add_property(owner, title, location, area, price, status):
    if status not in PROPERTY_STATUSES:
        raise ValueError("Invalid property status.")

    df = load_properties()
    numbers = [
        int(pid.split("-")[1])
        for pid in df["ID"]
        if pid.startswith("PROP-") and pid.split("-")[1].isdigit()
    ]
    new_id = f"PROP-{(max(numbers) + 1) if numbers else 1:03d}"
    records = json.loads(PROPERTIES_FILE.read_text())
    records.append({
        "ID": new_id,
        "Title": title,
        "Location": location,
        "Area (Sq.Ft)": area,
        "Price (Lakhs)": price,
        "Status": status,
        "Owner": owner,
    })
    _write_properties(records)
    return new_id


def update_property_status(owner, prop_id, status):
    if status not in PROPERTY_STATUSES:
        raise ValueError("Invalid property status.")

    load_properties()
    records = json.loads(PROPERTIES_FILE.read_text())
    for property_record in records:
        if property_record.get("ID") != prop_id:
            continue
        if property_record.get("Owner") != owner:
            raise ValueError("You can only update your own properties.")
        property_record["Status"] = status
        _write_properties(records)
        return

    raise ValueError("Property not found.")


def property_lookup():
    return {r["ID"]: r for r in load_properties().to_dict("records")}


def row_for(lookup, prop_id):
    return lookup.get(prop_id) or {
        "ID": prop_id,
        "Title": "(listing removed)",
        "Location": "-",
        "Area (Sq.Ft)": "-",
        "Price (Lakhs)": "-",
        "Status": "-",
        "Owner": "-",
    }


def save_upload(prop_id, orig, blueprint, threed, uploader):
    now = datetime.datetime.now()
    upload_id = f"{now.strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(3)}"
    folder = UPLOAD_ROOT / prop_id / upload_id
    folder.mkdir(parents=True, exist_ok=True)
    orig.convert("RGB").save(folder / "orig.png", format="PNG")
    blueprint.convert("RGB").save(folder / "blueprint.png", format="PNG")
    threed.convert("RGB").save(folder / "threed.png", format="PNG")
    meta = {
        "uploaded_by": uploader,
        "uploaded_at": now.strftime("%Y-%m-%d %H:%M"),
    }
    (folder / "meta.json").write_text(json.dumps(meta))
    return upload_id


def list_uploads(uploader=None, prop_id=None):
    results = []
    for prop_dir in UPLOAD_ROOT.iterdir():
        if not prop_dir.is_dir():
            continue
        if prop_id and prop_dir.name != prop_id:
            continue
        for upload_dir in prop_dir.iterdir():
            meta_file = upload_dir / "meta.json"
            if not upload_dir.is_dir() or not meta_file.exists():
                continue
            meta = json.loads(meta_file.read_text())
            if uploader and meta.get("uploaded_by") != uploader:
                continue
            results.append({
                "prop_id": prop_dir.name,
                "upload_id": upload_dir.name,
                "path": upload_dir,
                "meta": meta,
            })
    results.sort(key=lambda r: r["upload_id"], reverse=True)
    return results


def load_upload_images(path):
    return {
        "orig": Image.open(path / "orig.png").convert("RGB"),
        "blueprint": Image.open(path / "blueprint.png").convert("RGB"),
        "threed": Image.open(path / "threed.png").convert("RGB"),
    }