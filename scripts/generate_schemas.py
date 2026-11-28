"""Generate self-contained Draft-07 schemas consumed by Python and browser AJV."""
from gallery.contracts import ROOT, write


def obj(properties, required=None):
    return {"type": "object", "additionalProperties": False, "properties": properties,
            "required": list(properties) if required is None else required}


def string(pattern=None):
    return {"type": "string", "minLength": 1, **({"pattern": pattern} if pattern else {})}


def integer(minimum=0):
    return {"type": "integer", "minimum": minimum}


def array(items):
    return {"type": "array", "items": items}


version = {"const": 1}
repo = string(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
timestamp = string(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
filename = string(r"^\d{3,}\.(jpg|png|webp|gif|avif)$")
provenance = obj({"redistributable": {"const": True}, "source": string(), "license": string(),
                  "author": string(), "evidence": string()})
fields = {"id": string(r"^\d{3,}$"), "name": string(), "releaseTag": string(r"^album-\d{3,}$"),
          "cover": filename, "imageCount": integer(1), "totalBytes": integer(1),
          "tags": {**array(string()), "uniqueItems": True}, "provenance": provenance}
image = obj({"filename": filename, "order": integer(1), "width": integer(1), "height": integer(1),
             "bytes": integer(1), "sha256": string(r"^[a-f0-9]{64}$"),
             "format": {"enum": ["jpg", "png", "webp", "gif", "avif"]}})
schemas = {
    "manifest": obj({"schemaVersion": version, "updatedAt": timestamp, "repository": repo,
                     "albumCount": integer(), "imageCount": integer(), "totalBytes": integer(),
                     "uniqueImageCount": integer()}),
    "albums": obj({"schemaVersion": version, "updatedAt": timestamp, "repository": repo,
                   "albums": array(obj(fields))}),
    "album": obj({"schemaVersion": version, **fields, "images": {**array(image), "minItems": 1}}),
}
for name, schema in schemas.items():
    write(ROOT / "schemas" / f"{name}.schema.json",
          {"$schema": "http://json-schema.org/draft-07/schema#", **schema})
