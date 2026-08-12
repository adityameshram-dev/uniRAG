import re

js = open("static/JS/settings.js", encoding="utf-8").read()
html = open("templetes/workspace/settings.html", encoding="utf-8").read()

# All id= values present in the settings fragment
html_ids = set(re.findall(r'id="([^"]+)"', html))

# All #id selectors referenced in settings.js
js_selectors = set(re.findall(r'querySelector\("#([A-Za-z0-9_-]+)"\)', js))
js_getel = set(re.findall(r'getElementById\("([A-Za-z0-9_-]+)"\)', js))

referenced = js_selectors | js_getel

print("=== IDs referenced in settings.js but MISSING in settings.html ===")
missing = sorted(referenced - html_ids)
for m in missing:
    print("  MISSING:", m)

print("\n=== IDs present in settings.html never referenced (info only) ===")
# Only note ones that seem important
