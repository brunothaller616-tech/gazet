import re
import requests
from flask import Flask, Response, jsonify
from datetime import datetime
import xml.etree.ElementTree as ET

app = Flask(__name__)

WP_API = "https://www.gazetaesportiva.com/wp-json/wp/v2"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; RSSBot/1.0)",
    "Accept": "application/json"
}

def get_categories():
    try:
        r = requests.get(f"{WP_API}/categories?per_page=100", headers=HEADERS, timeout=10)
        r.raise_for_status()
        return {c["id"]: c["name"] for c in r.json()}
    except Exception as e:
        print(f"[WARN] categorias: {e}")
        return {}

def get_posts(per_page=50):
    try:
        r = requests.get(
            f"{WP_API}/posts",
            headers=HEADERS,
            params={
                "per_page": per_page,
                "orderby": "date",
                "order": "desc",
                "_embed": "wp:featuredmedia",
            },
            timeout=20
        )
        print(f"[INFO] posts status: {r.status_code}")
        r.raise_for_status()
        posts = r.json()
        print(f"[INFO] posts retornados: {len(posts)}")
        return posts
    except Exception as e:
        print(f"[ERROR] posts: {e}")
        return []

def get_image_url(post):
    # Método 1: jetpack
    img = post.get("jetpack_featured_media_url", "")
    if img:
        return img

    # Método 2: _embedded
    try:
        media_list = post.get("_embedded", {}).get("wp:featuredmedia", [])
        if media_list:
            media = media_list[0]
            sizes = media.get("media_details", {}).get("sizes", {})
            for size in ["large", "medium_large", "medium", "full"]:
                if size in sizes:
                    return sizes[size]["source_url"]
            src = media.get("source_url", "")
            if src:
                return src
    except:
        pass

    # Método 3: endpoint /media/{id}
    media_id = post.get("featured_media", 0)
    if media_id:
        try:
            r = requests.get(
                f"{WP_API}/media/{media_id}",
                headers=HEADERS,
                params={"_fields": "source_url"},
                timeout=8
            )
            src = r.json().get("source_url", "")
            if src:
                return src
        except:
            pass

    return ""

def build_rss(posts, categories):
    rss = ET.Element("rss", version="2.0")
    rss.set("xmlns:atom", "http://www.w3.org/2005/Atom")
    rss.set("xmlns:media", "http://search.yahoo.com/mrss/")
    rss.set("xmlns:content", "http://purl.org/rss/1.0/modules/content/")

    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Gazeta Esportiva - Últimas Notícias"
    ET.SubElement(channel, "link").text = "https://www.gazetaesportiva.com"
    ET.SubElement(channel, "description").text = "Feed RSS atualizado - Gazeta Esportiva"
    ET.SubElement(channel, "language").text = "pt-BR"
    ET.SubElement(channel, "lastBuildDate").text = datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")

    for post in posts:
        item = ET.SubElement(channel, "item")

        title = post.get("title", {}).get("rendered", "Sem título")
        ET.SubElement(item, "title").text = title
        ET.SubElement(item, "link").text = post.get("link", "")
        ET.SubElement(item, "guid", isPermaLink="true").text = post.get("link", "")

        date_str = post.get("date", "")
        try:
            dt = datetime.fromisoformat(date_str)
            pub_date = dt.strftime("%a, %d %b %Y %H:%M:%S +0000")
        except:
            pub_date = date_str
        ET.SubElement(item, "pubDate").text = pub_date

        for cat_id in post.get("categories", []):
            cat_name = categories.get(cat_id, "")
            if cat_name:
                ET.SubElement(item, "category").text = cat_name

        excerpt_raw = post.get("excerpt", {}).get("rendered", "")
        excerpt_clean = re.sub(r"<[^>]+>", "", excerpt_raw).strip()
        ET.SubElement(item, "description").text = excerpt_clean

        img_url = get_image_url(post)
        if img_url:
            enc = ET.SubElement(item, "enclosure")
            enc.set("url", img_url)
            enc.set("type", "image/jpeg")
            enc.set("length", "0")
            mc = ET.SubElement(item, "media:content")
            mc.set("url", img_url)
            mc.set("medium", "image")
            mc.set("type", "image/jpeg")
            mt = ET.SubElement(item, "media:thumbnail")
            mt.set("url", img_url)

    tree = ET.tostring(rss, encoding="unicode", xml_declaration=False)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{tree}'

@app.route("/rss")
@app.route("/feed")
@app.route("/")
def rss_feed():
    posts = get_posts(per_page=50)
    categories = get_categories()
    xml_content = build_rss(posts, categories)
    return Response(xml_content, mimetype="application/rss+xml; charset=utf-8")

# Rota de diagnóstico — acesse /debug para ver o que a API retorna
@app.route("/debug")
def debug():
    try:
        r = requests.get(
            f"{WP_API}/posts",
            headers=HEADERS,
            params={"per_page": 2, "orderby": "date", "order": "desc"},
            timeout=20
        )
        return jsonify({
            "status_code": r.status_code,
            "total_posts": r.headers.get("X-WP-Total"),
            "sample": r.json()[:1] if r.ok else r.text[:500]
        })
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route("/health")
def health():
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000, debug=True)
