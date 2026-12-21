# Examples

Synthetic data only. Copy `data/deadlines.example.json` to
`data/deadlines.json` (git-ignored) and `config.example.json` to
`config.json` (git-ignored), then edit the copies locally.

```bash
python3 -m career_intelligence summary
python3 -m career_intelligence next
python3 -m career_intelligence dashboard
python3 -m career_intelligence check
```

Never commit a real tracker, real deadlines, generated dashboards, or
personal config. The `.gitignore` already excludes those paths.
