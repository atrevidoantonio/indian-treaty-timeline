import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent.parent
out = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "og.png"
author = "Anthony Pérez Eisenbarth"
profile = "github.com/atrevidoantonio"

page = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Spectral:ital,wght@0,400;1,400&family=Roboto:wght@400&display=block" rel="stylesheet">
<style>
html,body{margin:0;width:2400px;height:1260px;background:#FFFFFF;overflow:hidden;color:#2d2d2d}
.copy{position:absolute;left:128px;top:0;bottom:190px;width:820px;display:flex;flex-direction:column;justify-content:center}
blockquote{margin:0;max-width:800px;text-wrap:balance;font:400 40px/1.42 Spectral,Georgia,serif;color:#5a5a5a;text-indent:-.42em}
.attribution{margin-top:22px;max-width:700px;font:400 27px/1.38 Roboto,sans-serif;color:#8a8a8a}
.fact{margin:60px 0 0;max-width:800px;font:400 62px/1.17 Spectral,Georgia,serif;letter-spacing:-.008em;text-wrap:balance}
.fact b{font-weight:400;color:#a8432f}
.source{margin-top:22px;font:400 27px/1.38 Roboto,sans-serif;color:#8a8a8a}
h1{margin:52px 0 0;font:400 38px/1.25 Spectral,Georgia,serif}
.author{position:absolute;left:128px;bottom:82px;font:italic 400 34px/1.2 Spectral,Georgia,serif;color:#5a5a5a}
.author span{margin-left:28px;font:400 27px/1 Roboto,sans-serif;font-style:normal;color:#a3a3a3}
svg{position:absolute;left:0;top:0;font-family:Roboto,sans-serif}
</style></head><body>
<svg id="chart" width="2400" height="1260"></svg>
<div class="copy">
<blockquote>“With wild men, as with wild beasts, the question whether to fight, coax, or run, is a question merely of what is easiest or safest.”</blockquote>
<div class="attribution">Francis A. Walker, former Commissioner of Indian Affairs, <i>The Indian Question</i>, 1874</div>
<p class="fact">The median ratified treaty paid <b>1.8 cents</b> an acre. Public land sold for no less than $1.25.</p>
<div class="source">Median stated payment across 134 ratified treaties, 1784 to 1868</div>
<h1>A Timeline of the “Indian Problem”</h1></div>
<div class="author">AUTHOR<span>PROFILE</span></div>
<script>
const annual = DATA
const svgNamespace = 'http://www.w3.org/2000/svg'
const chart = document.getElementById('chart')
const draw = (tag, attributes, text) => {
  const node = chart.appendChild(document.createElementNS(svgNamespace, tag))
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value)
  if (text != null) node.textContent = text
  return node
}
const left = 1110, right = 2300
const firstYear = annual[0].year, lastYear = annual[annual.length - 1].year
const x = year => left + (year - firstYear) / (lastYear - firstYear + 1) * (right - left)
const barWidth = (right - left) / (lastYear - firstYear + 1) * .72
const panels = [
  { title: 'Treaties and agreements signed', top: 170, height: 200, parts: [['ratified', '#a8432f'], ['unratified', '#e39a86'], ['agreement', '#a3a3a3']] },
  { title: 'Land ceded, millions of acres', top: 470, height: 200, parts: [['treaty_acres', '#a8432f'], ['other_acres', '#a3a3a3']] },
  { title: 'Army engagements with Native opponents', top: 770, height: 200, parts: [['engagements', '#2d2d2d']] },
]
for (const panel of panels) {
  const total = row => panel.parts.reduce((sum, [key]) => sum + row[key], 0)
  const maximum = Math.max(...annual.map(total))
  const base = panel.top + panel.height
  draw('text', { x: left, y: panel.top - 22, 'font-size': 24, fill: '#2d2d2d' }, panel.title)
  for (const row of annual) {
    let y = base
    for (const [key, colour] of panel.parts) {
      const height = row[key] / maximum * panel.height
      if (height <= 0) continue
      y -= height
      draw('rect', { x: x(row.year), y, width: barWidth, height, fill: colour })
    }
  }
  draw('line', { x1: left, x2: right, y1: base + .5, y2: base + .5, stroke: '#7d7d7d', 'stroke-width': .7 })
}
const axis = panels[2].top + panels[2].height
for (let year = 1800; year <= 1900; year += 20) {
  draw('line', { x1: x(year) + barWidth / 2, x2: x(year) + barWidth / 2, y1: axis, y2: axis + 8, stroke: '#7d7d7d', 'stroke-width': .7 })
  draw('text', { x: x(year) + barWidth / 2, y: axis + 38, 'font-size': 22, fill: '#5a5a5a', 'text-anchor': 'middle' }, year)
}
document.body.dataset.ready = '1'
</script></body></html>"""

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    tab = browser.new_page()
    tab.route("http*://**", lambda route: route.abort())
    tab.goto((root / "index.html").as_uri())
    annual = tab.evaluate("annual")
    html = root / "og_render.html"
    html.write_text(page.replace("DATA", json.dumps(annual)).replace("AUTHOR", author).replace("PROFILE", profile), encoding="utf-8")
    tab = browser.new_page(viewport={"width": 2400, "height": 1260})
    tab.goto(html.as_uri())
    tab.wait_for_selector("body[data-ready='1']")
    tab.evaluate("document.fonts.ready")
    tab.screenshot(path=str(out))
    browser.close()
html.unlink()
