# EnviroStyle Python API

```python
from envirostyle import compose_three, analyze_context, palette_review_decision

candidate = compose_three('fiume', locked_hex='#63A8A6')
for item in candidate['proposals']:
    print(item['name'], item['colors'], item['accessibility']['summary'])
    review = palette_review_decision(item)
    print(review['manual_actions'])

summary = analyze_context([
    {'id':'1','name':'Fiumi Puglia sud','geometry':'line','renderer':'single','fields':[]},
    {'id':'2','name':'NDVI','geometry':'raster','renderer':'protected','fields':[]},
])
print(summary)
```

The Python engine does not import QGIS and therefore can be used in a FastAPI backend, a CLI or a Jupyter notebook. The QGIS plugin is the graphics renderer/adapter. All automations use a preview-and-approval model.
