# Roadmap

What's left to do, most important first. Finished work moves to
[CHANGELOG.md](CHANGELOG.md). Link each item to its issue.

## Next

- [ ] Protect `main` on GitHub with `.github/rulesets/main.json`, requiring
      one approving review, once this setup is merged.
- [ ] Data access: a shared loader that reads volumes from the Hamburg
      WEBKNOSSOS server or the TIFF stacks on NEMO, with a dataset catalogue
      in `data/`, and `data/README.md` describing both sources.
- [ ] Keep access tokens out of git: a git-ignored `.env` with a committed
      `.env.example`, and a secret check (gitleaks) before each commit as
      well as on GitHub.
- [ ] Workstreams: one folder per question under `notebooks/`, each with a
      README naming the question, the people and the status.
- [ ] Issue forms for a biological question and for asking for help, labels
      (`needs-biology-input`, `needs-coding-help`, `good-first-task`), and a
      project board for who's doing what.
- [ ] Turn off the wiki and Discussions, so everything lives in the
      repository, the issues and Slack.

## Later

- [ ] Fill in the team's names in `CITATION.cff`.
- [ ] Replace the example code, notebook and Fiji script with the project's
      own once there is some.
