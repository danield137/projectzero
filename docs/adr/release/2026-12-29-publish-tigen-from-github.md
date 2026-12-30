---
status: accepted
date: 2026-12-29
decision-makers: Daniel Dror
---

# Publish tigen from GitHub when a merge brings a new version

## 1. Context and Problem Statement

Every tigen version so far was published by hand. Nothing makes sure that the uploaded files are the ones that were tested, and steps get forgotten: 0.5.5 has been on PyPI since August, but it was never tagged.

How can releases run on their own, while Daniel still decides what gets published?

## 2. Decision Drivers

* Daniel picks the version and has the last word, because a version on PyPI can't be replaced.
* The published files are the tested ones, and the tag shows the commit they were built from.
* A merge without a new version doesn't publish or ask for anything.
* A release that breaks halfway can be finished.
* No PyPI password or token is stored on GitHub.

## 3. Considered Options

* Publish when a merge brings a new version, after approval
* Publish when Daniel pushes a version tag
* Publish the current version if it has no tag
* Keep publishing by hand

## 4. Decision Outcome

Chosen option: "Publish when a merge brings a new version, after approval", because raising the version is already how Daniel decides to release. Everything after that can run on its own, and the approval keeps the last word with him.

### 4.1 Before and After

These are sequence diagrams, because the decision changes who does which step, and in what order.

#### 4.1.1 Before

```mermaid
sequenceDiagram
    actor Daniel
    participant GitHub
    participant PyPI
    Daniel->>GitHub: Push a new version
    Daniel->>Daniel: Build the package
    Daniel->>PyPI: Upload the package
    Daniel->>GitHub: Push the tag
```

#### 4.1.2 After

```mermaid
sequenceDiagram
    actor Daniel
    participant GitHub
    participant PyPI
    Daniel->>GitHub: Merge a new version
    GitHub->>PyPI: Ask if the version is new
    GitHub->>GitHub: Build the package and run the checks
    GitHub->>Daniel: Ask for approval
    Daniel->>GitHub: Approve
    GitHub->>PyPI: Upload the package
    GitHub->>GitHub: Add the tag
```

### 4.2 Consequences

* Good, because people get exactly the files that were tested, and a tag means that the version is on PyPI.
* Good, because PyPI trusts the workflow itself, through [Trusted Publishing](https://docs.pypi.org/trusted-publishers/). There is no password or token to leak or renew.
* Bad, because PyPI knows the workflow by its file name and environment. Renaming either one stops releases until the settings on PyPI are changed too.
* Bad, because the build tool, hatchling, has to stay on one exact version. A re-run can build the package again, and PyPI only accepts a file twice if it is identical.
* Bad, because an unfinished release has a branch, for example `unfinished-release-v0.6.0-1a2b3c4`. GitHub only lets a workflow tag a commit whose workflow files are also on some branch, and `main` may have other ones by the time Daniel approves. If they change in the first minute, before that branch exists, the release stops before anything is published.
* Bad, because fixing a version that failed its checks takes another new version. Only a new version starts a release.

### 4.3 Confirmation

A dry run on GitHub covered merges without a new version, failed checks, PyPI being down, and both ways to re-run a release that broke halfway. The first real release has to show that PyPI accepts the workflow, and that nothing is published before the approval.

## 5. Pros and Cons of the Options

### 5.1 Publish when a merge brings a new version, after approval

* Good, because a release takes one merge and one click.
* Good, because the tag comes last, so it can't point to something that was never published.
* Bad, because the workflow has to find out whether a version is new, and it can't release while PyPI is down.

### 5.2 Publish when Daniel pushes a version tag

* Good, because it is the most common setup, and the workflow doesn't have to tag anything.
* Bad, because the version has to be right in two places, the merge and the tag.
* Bad, because the tag is there before the checks have passed, so a failed release leaves a tag without a package.

### 5.3 Publish the current version if it has no tag

* Good, because it only needs information that is on GitHub.
* Bad, because 0.5.5 has no tag, so the next merge would try to publish it again.

### 5.4 Keep publishing by hand

* Good, because there is nothing to set up or maintain.
* Bad, because the problems above stay: untested files can be published, and steps can be forgotten.

## 6. More Information

* How to release: [CONTRIBUTING.md](../../../CONTRIBUTING.md#releasing-tigen)
