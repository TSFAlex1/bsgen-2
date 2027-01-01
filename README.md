# The BSGen 2 wiki

The source of <https://wiki.bsgen2.beatvault.co.uk/>. The app itself is on the [default branch](https://github.com/TSFAlex1/bsgen-2).

- `pages/` has the text, one Markdown file for each page. The first lines are its title and description.
- `build.py` makes the website in `site/` from it. The result is committed, so the host has nothing to build.
- `pages/settings.json` lists the app's settings. `python export.py path/to/bsgen-2` makes it again from a copy of the app.

```bash
pip install markdown
```

```bash
python build.py --serve
```

## Hosting

On Vercel the project's **Root Directory** is `site`, for this branch as for the default one. Under **Settings → Domains**, `wiki.bsgen2.beatvault.co.uk` is assigned to **Preview** with the branch `wiki`.

Like the app, this is under the AGPL-3.0-or-later.
