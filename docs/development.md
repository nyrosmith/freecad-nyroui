# Development

← [Back to README](../README.md)

- **Architecture:** [Architecture.md](Architecture.md)
- **Integration tests:** [tools/tests/README.md](../tools/tests/README.md)
- **README screenshots and GIFs** (record with `LANG=en_US.UTF-8` for English number formats): `tools/screenshots.py`, `tools/demo_gif.py`, `tools/error_gif.py`

## Translations

English and German are included. To update the German translation after text changes:

```
python3 tools/update_translations.py de
pyside6-lrelease freecad/NyroUI/resources/translations/NyroUI_de.ts
```
