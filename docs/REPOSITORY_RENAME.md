# Repository Rename Preparation

The active repository remains:

`https://github.com/aliafacan/zorin-desktop-studio`

The planned destination is `https://github.com/aliafacan/linux-desktop-studio`.
This repository has not been renamed and no remote or branch was changed.

After the GitHub rename is performed by the owner:

1. Confirm GitHub's redirect and update `origin` with `git remote set-url origin`.
2. Update the README badges, clone/install commands, release and issue links.
3. Update AppStream homepage, bugtracker, VCS, screenshot URLs, and Flatpak
   manifest source URLs.
4. Update CI workflow references and any SourceDock integration documentation.
5. Run the repository URL inventory below and review every result before commit:

```bash
rg -n 'github\.com/aliafacan/(zorin-desktop-studio|linux-desktop-studio)' \
  README.md README.tr.md docs packaging .github
```

The technical package ID, old executable, Flatpak App ID, config/data paths,
GSettings schemas, extension UUIDs, `.zdsprofile` format, and SourceDock
contract remain unchanged for existing users. A future technical migration
would require a separate versioned migration plan.
