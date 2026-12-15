#!/usr/bin/env python3
import json
import os

from ansible.utils.plugin_docs import get_docstring
from antsibull_docs_parser.md import MDFormatter, to_md
from antsibull_docs_parser.parser import Context, parse
from jinja2 import Environment, FileSystemLoader

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(BASE, "docs")

# source directory -> ansible plugin type (also the name field in DOCUMENTATION)
SOURCES = {"library": "module", "lookup_plugins": "lookup", "inventory": "inventory"}

def as_list(val):
    # ansible allows fields like description or author to be a string or a list of strings
    if val is None:
        return []
    return [val] if isinstance(val, str) else list(val)


class ReadableMDFormatter(MDFormatter):
    # keeps the generated markdown readable, only pipes need to be escaped as they would break tables
    def format_text(self, part):
        return part.text.replace("|", "\\|")

    def format_code(self, part):
        return f"`{part.text}`"

    def format_italic(self, part):
        return f"*{part.text}*"

    def format_bold(self, part):
        return f"**{part.text}**"

    def format_link(self, part):
        return f"[{part.text}]({part.url})"


def md(text):
    # renders ansible markup like C(), I() or L() as markdown, paragraphs are kept in one line to fit into tables
    return to_md(parse(as_list(text), Context()), formatter=ReadableMDFormatter(), par_sep=" ").strip()


def describe(entry):
    return md(entry.get("description"))


def fmt_default(val):
    if val is None:
        return ""
    return f"`{str(val).lower() if isinstance(val, bool) else val}`"


def params(options):
    return [
        {
            "name": name,
            "description": describe(opt),
            "required": opt.get("required", False),
            "default": fmt_default(opt.get("default")),
            "choices": ", ".join(f"`{c}`" for c in opt.get("choices", [])),
            "type": opt.get("type") or "str",
        }
        for name, opt in sorted(options.items())
    ]


def return_values(returns):
    rets, multi_samples = [], []
    for name, ret in sorted(returns.items()):
        sample = ret.get("sample")
        if isinstance(sample, (dict, list)):
            # complex samples are rendered as json blocks below the table
            ref = f"sample_{name}"
            multi_samples.append((ref, json.dumps(sample, indent=2)))
            sample = f"[{ref}](#sample-{ref})"
        elif sample is not None:
            sample = str(sample).replace("|", "\\|").replace("\n", " ")
        rets.append(
            {
                "name": name,
                "description": describe(ret),
                "returned": ret.get("returned", ""),
                "type": ret.get("type", ""),
                "sample": sample or "",
            }
        )
    return rets, multi_samples


def main():
    env = Environment(loader=FileSystemLoader(DOCS), trim_blocks=True, lstrip_blocks=True)
    template = env.get_template("module.md.j2")
    count = 0

    for directory, plugin_type in SOURCES.items():
        for filename in sorted(os.listdir(os.path.join(BASE, directory))):
            if not filename.endswith(".py") or filename == "__init__.py":
                continue

            source_path = os.path.join(BASE, directory, filename)
            doc, examples, returndocs, metadata = get_docstring(source_path, fragment_loader=None, plugin_type=plugin_type)
            if not doc:
                print(f"Warning: could not parse {source_path}")
                continue

            returns, multi_samples = return_values(returndocs or {})
            markdown = template.render(
                module_name=doc.get(plugin_type, "unknown"),
                short_description=md(doc.get("short_description")),
                description=[md(d) for d in as_list(doc.get("description"))],
                options=params(doc.get("options", {})),
                returns=returns,
                multi_samples=multi_samples,
                examples=(examples or "").strip(),
                authors=as_list(doc.get("author")),
                version_added=doc.get("version_added", ""),
                requirements=[md(r) for r in as_list(doc.get("requirements"))],
                status=", ".join(metadata.get("status", [])),
                supported_by=metadata.get("supported_by", ""),
            )

            prefix = "" if plugin_type == "module" else f"{plugin_type}_"
            out_path = os.path.join(DOCS, f"{prefix}{filename[:-3]}.md")
            with open(out_path, "w") as f:
                f.write(markdown.rstrip() + "\n")
            print(f"Generated {out_path}")
            count += 1

    print(f"\nDone. {count} docs generated.")


if __name__ == "__main__":
    main()
