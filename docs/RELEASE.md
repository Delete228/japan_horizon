# Releasing Japan Horizon

## Merge a branch into main

1. Start from the latest `origin/main`. Push your changes to a topic branch. Use `codex/<topic>` for agent work.
2. Open [New pull request](https://github.com/Delete228/japan_horizon/compare). Set **base** to `main` and **compare** to your branch. Review the diff, then click **Create pull request**. If the PR is a draft, select **Ready for review** when it is ready.
3. Wait for **Rust and driving tests** to pass and resolve any review requests. Click **Merge pull request**, then **Confirm merge**. Check that your changes appear on `main`. Full builds and publication require a separate manual run.

## How to build or release the game

1. Open [Actions → Build and release](https://github.com/Delete228/japan_horizon/actions/workflows/release.yml) and click **Run workflow**.
2. Select a branch. To test your branch, leave publishing off. Find the results under **Artifacts** for that run. The APK stays unsigned on branches other than `main`. For `main`, download `signed-Android`.
3. For a public release, select `main` and check **Publish all four builds to GitHub Releases (main only)**. Click **Run workflow** to confirm. If you enable publishing on another branch, the workflow stops before building.
4. For a release, wait for **Sign Android** and **Publish GitHub Release** to finish. The workflow creates the tag and release. Open [Releases](https://github.com/Delete228/japan_horizon/releases) and check that the four packages and `SHA256SUMS` are attached.

## What the workflow checks

1. Pull requests run formatting checks, tests and Clippy without the client or renderer, validate source artwork with `jh-art/authoring` and run headless driving and drifting scenarios through MCP. These checks produce no installation packages.
2. On a manual run, the [workflow](../.github/workflows/release.yml) checks the entire project with default features and with all features, runs the driving scenarios and builds four packages. On `main`, once all builds pass, a separate job signs the universal APK without checking out the repository. It verifies alignment and the certificate’s SHA-256 fingerprint. The build checks the application ID, entry point, four ABIs and the absence of the debug API and `INTERNET` permission.
3. Only the publication job gets `contents: write`. It uploads the signed APK, the macOS ARM64, Windows x64 and Linux x64 archives and `SHA256SUMS` to [GitHub Releases](https://github.com/Delete228/japan_horizon/releases). To verify the downloads, save all four packages and `SHA256SUMS` in one directory and run `sha256sum -c SHA256SUMS` there. On macOS, use `shasum -a 256 -c SHA256SUMS`. You still need to test drive the build on the device.

## Versions and reruns

A tag such as `v0.1.11-build.10002` combines the version in the root `Cargo.toml` with the build number. The build number is 10,000 plus `github.run_number`. Pull request runs also use numbers. If you move or replace the workflow, keep Android’s `versionCode` increasing. Compare the new value with the latest published one before merging.

Rerun failed jobs in Actions for the same commit to keep the build number. Intermediate files expire after three days. After that, rerun all jobs. An existing published release with the same tag and commit remains unchanged. If the tag conflicts or a draft remains, inspect the SHA and contents manually. Open a new pull request for code fixes.

## Android signing key

The `android-release` environment in GitHub Actions only allows the `main` branch. It requires two [GitHub Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

- `JH_ANDROID_KEYSTORE_BASE64` contains a Base64-encoded PKCS#12 keystore with a single key named `release`.
- `JH_ANDROID_STORE_PASSWORD` contains the password for both the keystore and the key.

Back up the key and password outside Git. The workflow pins the public certificate’s fingerprint. Changing the key may prevent users from installing updates over an existing version. See [Android app signing](https://developer.android.com/studio/publish/app-signing).

For local runs, use the standard commands in the [README](../README.md). The `JH_BUILD_NUMBER` variable is for CI. When it is set, the Android script produces only an unsigned intermediate file. Local builds keep the application ID `org.japanhorizon.engine`.
