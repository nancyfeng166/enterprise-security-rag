with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add --g2 to :root definition
content = content.replace(
    '            --scb: {SCB};\n        }\n        html, body, .stApp',
    '            --scb: {SCB};\n            --g2: {G2};\n        }\n        html, body, .stApp'
)

# Remove unused CUSR, CHBD from dark branch
content = content.replace(
    '        CUSR, CHBD = "#0d1117", "#30363d"\n        IBG, IBD = "#161b22", "#30363d"',
    '        IBG, IBD = "#161b22", "#30363d"'
)

# Remove unused G1, G2, G3 from dark branch, keep G2
content = content.replace(
    '        SCB = "#484f58"\n        G1, G2, G3 = "#58a6ff", "#1f6feb", "#0d419d"',
    '        SCB, G2 = "#484f58", "#1f6feb"'
)

# Remove unused CUSR, CHBD from light branch
content = content.replace(
    '        CUSR, CHBD = "#f8fbff", "#f0f0f0"\n        IBG, IBD = "#fafbfc", "#e0e0e0"',
    '        IBG, IBD = "#fafbfc", "#e0e0e0"'
)

# Remove unused G1, G3 from light branch, keep G2
content = content.replace(
    '        SCB = "#c0c0c0"\n        G1, G2, G3 = "#1a5276", "#2e86c1", "#85c1e9"',
    '        SCB, G2 = "#c0c0c0", "#2e86c1"'
)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("Done: --g2 added, unused vars cleaned")
