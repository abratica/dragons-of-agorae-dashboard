# The Dragons of Agorae: production board

A static site (GitHub Pages) for planning the series. All content lives in `data/*.json`:
`decisions`, `seasons`, `episodes`, `world`, `phases`. Images are in `assets/`.
Tabs: Home (to-dos), Characters, World, History, Story, Style guide. Data files also include `tasks`, `history` and `style`. Edit the JSON and push; the site reads it on load.

## Where the content lives

Notion is the source of truth: the "The Dragons of Agorae" page and its databases (To-dos, Canon, Characters, World, History, Seasons, Episodes, Art library, Style guide, Workflow). The **Sync from Notion** GitHub Action (`.github/workflows/sync-notion.yml`) runs `scripts/build_from_notion.py` every 30 minutes, or on demand from the Actions tab, and commits fresh `data/*.json`. Pictures uploaded to Notion are copied into `assets/notion/`, since Notion's file links expire.

It needs a repo secret `NOTION_TOKEN` from a Notion internal integration that has access to the parent page.
