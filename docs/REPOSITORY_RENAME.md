# Repository Rename Preparation

The repository is now active at:

`https://github.com/aliafacan/linux-desktop-studio`

The previous repository name was `zorin-desktop-studio`; GitHub redirects are
expected to preserve historical links. The local `origin` remote points to the
new repository. No other remote or branch was changed.

After the GitHub rename:

1. Confirm GitHub's redirect and keep `origin` pointed at the new repository.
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
