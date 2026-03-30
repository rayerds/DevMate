---
name: project-planning
description: Use this skill for software build requests that benefit from explicit planning, file-by-file implementation, and reusable project scaffolding.
---

# project-planning

## Overview
This skill standardizes how DevMate decomposes a build request into research, planning, implementation, and validation.

## Instructions
1. Use `write_todos` to break the task into small steps.
2. Research first, then implementation:
   - `search_web` for external best practices or current APIs
   - `search_knowledge_base` for internal templates, standards, or prior patterns
3. Before changing files in an existing codebase, inspect the tree with `ls` and read likely targets with `read_file`.
4. Prefer editing existing files with `edit_file`; only create new files with `write_file` when necessary.
5. End with a concise summary of what changed, where the files were written, and any remaining follow-up checks.
