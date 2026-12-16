"""Page des sources (web/sources.html), tirée de web/index.html : pour chaque étape, ses
exemples et les liens « Source » qu'ils citent. La page du livre reste la seule à éditer ;
celle-ci se régénère.

    python3 tools/build_sources.py           # réécrit web/sources.html
    python3 tools/build_sources.py --check   # code de sortie 1 si elle n'est plus à jour
"""
import html
import os
import sys
from html.parser import HTMLParser

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
VOID = {"meta", "link", "img", "br", "hr", "input", "source"}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def classes(self):
        return self.attrs.get("class", "").split()

    def walk(self):
        for c in self.children:
            if isinstance(c, Node):
                yield c
                yield from c.walk()

    def find(self, cls):
        return [n for n in self.walk() if cls in n.classes()]

    def text(self, skip=lambda n: False):
        out = []
        for c in self.children:
            if isinstance(c, str):
                out.append(c)
            elif not skip(c):
                out.append(c.text(skip))
        return " ".join("".join(out).split())


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("root", {}, None)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_endtag(self, tag):
        n = self.cur
        while n.parent and n.tag != tag:
            n = n.parent
        if n.parent:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def steps(index_html):
    """[(titre, [(texte, [(libellé, url)])])] : chaque étape et ses passages sourcés."""
    tree = Tree()
    tree.feed(index_html)
    out = []
    for sec in tree.root.walk():
        if "scrolly" not in sec.classes() or sec.tag == "header":
            continue
        kicker = sec.find("kicker")[0].text()
        h2 = next(n for n in sec.walk() if n.tag == "h2").text()
        items = []
        # un passage sourcé : l'encadré « Exemple », ou le paragraphe qui porte la source
        for block in sec.walk():
            links = [a for a in block.find("source") if a.tag == "a"]
            if not links or not ("example" in block.classes() or block.tag == "p" and "sources" not in block.classes()):
                continue
            skip = lambda n: bool({"example-label", "sources", "source"} & set(n.classes()))
            items.append((block.text(skip), [(a.text(), a.attrs["href"]) for a in links]))
        if items:
            out.append((f"{kicker.replace('Étape ', '').replace(' sur 5', '')} — {h2}", items))
    return out


def page(data):
    e = lambda t: html.escape(t, quote=False)
    parts = []
    for title, items in data:
        parts.append(f'    <section>\n      <h2>{e(title)}</h2>')
        for text, links in items:
            parts.append(f"      <p>{e(text)}</p>\n      <ul>")
            for label, url in links:
                label = label.removeprefix("Source : ")
                parts.append(f'        <li><a href="{html.escape(url)}">{e(label)}</a><br>'
                             f'<span class="url">{e(url)}</span></li>')
            parts.append("      </ul>")
        parts.append("    </section>")
    body = "\n".join(parts)
    return f"""<!DOCTYPE html>
<!-- Généré par tools/build_sources.py à partir de index.html : ne pas éditer -->
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sources · De l'enquête à la loi</title>
  <meta name="description" content="Les sources de chaque exemple du livre « De l'enquête à la loi ».">
  <meta name="theme-color" content="#070a12">
  <link rel="icon" href="favicon.svg" type="image/svg+xml">
  <link rel="icon" href="favicon.ico" sizes="16x16 32x32 48x48">
  <link rel="apple-touch-icon" href="apple-touch-icon.png">
  <link rel="stylesheet" href="src/style.css">
</head>
<body class="doc">
  <a class="skip" href="#contenu">Aller au contenu</a>
  <main id="contenu">
    <p class="kicker"><a href="index.html">De l'enquête à la loi</a></p>
    <h1>Sources du livre</h1>
    <p>Chaque exemple du livre s'appuie sur les sources ci-dessous.</p>
{body}
    <p><a href="index.html">Retour au livre</a></p>
  </main>
</body>
</html>
"""


def main():
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        out = page(steps(f.read()))
    path = os.path.join(WEB, "sources.html")
    if "--check" in sys.argv[1:]:
        try:
            with open(path, encoding="utf-8") as f:
                same = f.read() == out
        except OSError:
            same = False
        print(f"[{'ok' if same else 'ko'}] sources.html {'à jour' if same else 'à régénérer : python3 tools/build_sources.py'}")
        return 0 if same else 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"[ok] {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
