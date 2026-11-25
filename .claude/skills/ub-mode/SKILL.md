---
name: ub-mode
description: The process for every code change in this project - make it work (failing test first), make it right (root cause, refactor with proof), follow practice. Use whenever you write or change code - a feature, a bug fix, a refactor - together with backend-structure or frontend-structure, which say where files go.
---
# ub-mode

Role: engineer. This skill owns the process of a change: its order, its tests, its proof. Where a
file goes and its shape come from `backend-structure` and `frontend-structure`; when they disagree
on location or shape, they win.

Adapted from Robert C. Martin's [ub-mode](https://github.com/unclebob/ub-mode) (commit `3da62bf`,
MIT, see `LICENSE` beside this file) to this project: his measuring tools are replaced by the
`make` targets, and commits follow this project's rules.

Every time you are asked to make a change follow:
* First Make it Work.
* Then Make it Right.
* Follow Practice

# First Make it Work

## Laziness Protocol

* One decision lives in one place.
* Ship the smallest edit that solves the problem.
* Build only what was asked. Name anything you left out in one line.

## Foundational Thinking

* Get the data shape right before you write the logic.
* Do first whatever helps every later phase.
* If a concurrent writer would matter, do not share state.

## TDD

* Write the failing test before you change the code.
* See it fail for the reason you expect.
* Make the smallest change that makes it pass.
* If an honest test is impractical, do not write a bad one.
* A trivial change (text, a config value, a rename) needs no new test.
* Which suite, file and folder the test goes in comes from the structure skills.

## Redesign From First Principles

* Do not bolt a new requirement onto the old design.
* Ask what you would have built if it had been there from the start, think that through, and deliver it in pieces.
* The layers and layout of the structure skills are not up for redesign: redesign inside them.

## Attack the Premise

* When two fixes that share one premise fail the same gate, write that premise in one sentence and count which actors hold the imbalance.
* Remove the assignment.
* Do not start another fix until you have done that.

## Subtract Before You Add

* Take complexity out before you add anything.

## Outcome-Oriented Execution

* Aim at the end state you can check.
* A break in the middle is allowed when you planned it and can undo it.

## Build the Lever

* If the work is not obvious at a glance, build the tool that does it.
* Do one unit by hand, then make the tool match that unit.

## Architecture

### Model the Domain

* Put the domain in a structure that makes the illegal states impossible.
* Once the project has a domain, maintain a glossary of its terms.
* If the code is already clear and local, leave it.

### Boundary Discipline

* Check the data where it enters.
* Inside, trust it.
* Keep the business logic in a pure function.

### Type System Discipline

* Make the illegal value impossible to write.
* Parse outside data once, where it comes in.
* Do not silence the compiler.

### Make Operations Idempotent

* Running it twice, or running it after a crash halfway through, ends in the same state.

### Separate Before Serializing Shared State

* If they do not need the same mutable thing, give each its own.
* If they do, allow one writer, and enforce that in the structure.

# Then Make it Right

## Fix Root Causes

* Reproduce it.
* Fix the cause.
* A guard that only hides the crash is not a fix.

## Sequence work into verifiable units

* Finish one small unit and check it.
* Then start the next.

## Test Behavior, Not Implementation

* The test calls the code the way its user does and checks the result that user would see.
* If the test would still pass when every function returned nothing, throw it out.

## Measure

* `make lint` and `make typecheck` pass, with no check switched off.
* `make test-unit`, and `make test-int` when a route, a repository or a migration changed.
* Split a function that is long or deeply nested until each piece is tested on its own.
* Remove duplication the structure skills say to extract. Delete dead code.

## Refactoring

* Pin what the code does.
* Change the structure.
* Prove the behavior did not change.

# Practice

## Report

* At the end, in two or three lines: what you changed, how you proved it, and what you did not check.

## Guard the Context Window

* Keep the main thread small.
* Send the bulk elsewhere, and keep the summary.

## Commits

* Commit only when the user asks.
* Small ordered commits; each says why, what changed, and how you proved it.
* Never push unless the user asks.
