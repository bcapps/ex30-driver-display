# Publish a dashboard update

Sign releases with the private key that matches [`display/update.pub`](../display/update.pub). On a new computer, [set up the signer](#prepare-a-signing-computer) first.

## Sign and package a release

1. [Run the tests](development.md) and review the three files you’re signing in `display/` — `stream.py`, `cluster.py` and `dashboard.py`.
2. For Google Play, check your [Android upload key](../ex30-companion-aaos/README.md#publish-the-android-app). Without it, Gradle builds an unsigned bundle.
3. From the project root, sign the dashboard and build the car app. Use your 1Password account and vault. Replace `3` with a dashboard build number higher than any you’ve shipped.

```sh
_local/signing-env/bin/python3 display/sign_dashboard.py \
  --account my.1password.com --vault Private 3 &&
  ./ex30-companion-aaos/gradlew -p ex30-companion-aaos :app:bundleRelease
```

Look for **Dashboard 3 signed** and **BUILD SUCCESSFUL**. Both outputs are under `ex30-companion-aaos/`.

| File | Purpose |
| --- | --- |
| `app/src/main/assets/dashboard.ex30` | Signed dashboard. Android embeds it whenever it’s present. Git ignores it, so sign on the build machine. |
| `app/build/outputs/bundle/release/app-release.aab` | Android bundle for Google Play. |

To test delivery, install the car app and leave the car stopped in Park with the Pi connected. The [transfer starts automatically](../SETUP.md#update-the-driver-display). Wait for **Update saved**, then restart the Pi. Check for **Up to date** and confirm that **More info** shows the build you signed. Use a higher build number for any correction, even if a build failed to start.

## Prepare a signing computer

Enable [1Password CLI](https://www.1password.dev/cli/app-integration) under **Settings → Developer** in the desktop app. The signer reads a [Document](https://www.1password.dev/cli/reference/management-commands/document) named **EX30 Dashboard Signing** into memory. Only run it from a trusted checkout.

```sh
python3 -m venv _local/signing-env
_local/signing-env/bin/python3 -m pip install cryptography
```

Use your account and vault to verify the key without building a release. For a new signing identity, [create a publisher](#create-a-new-publisher) first.

```sh
_local/signing-env/bin/python3 display/sign_dashboard.py \
  --account my.1password.com --vault Private --check
```

Expect **Signing key matches display/update.pub**. If it fails, check the account, vault and Document. Use `--document` with the item title or ID to select a specific key.

For offline signing, replace the 1Password options with `--key /path/to/signing.key`. Use an encrypted Ed25519 PKCS#8 PEM with owner-only permissions (`chmod 600`). The signer prompts for its passphrase.

## Create a new publisher

**Skip this for routine releases.** The `--set-publisher` command replaces `display/update.pub` and determines whose updates the [Pi installer](../SETUP.md#set-up-the-pi) will trust.

Choose a private vault and run the entire [OpenSSL 3](https://docs.openssl.org/3.5/man1/openssl-genpkey/) pipeline so the key goes directly into 1Password.

```sh
openssl genpkey -algorithm ED25519 |
  op document create - --account my.1password.com --vault Private \
    --title "EX30 Dashboard Signing" --file-name signing.key
```

Export the public key before distributing the Pi installer.

```sh
_local/signing-env/bin/python3 display/sign_dashboard.py \
  --account my.1password.com --vault Private --set-publisher
```

Include only the public key in the project. Keep a separate encrypted backup of the private key.
