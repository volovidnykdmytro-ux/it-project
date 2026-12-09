#!/usr/bin/env bash
set -e
git init -b main
git config user.name "Dmytro Volovidnyk"
git config user.email "volovidnuk2007@gmail.com"
git add .gitignore requirements.txt README.md
git commit -m "chore: initial project structure and documentation"

git checkout -b dev
git checkout -b feature/booking-engine
git add models.py services/ seed_data.py
git commit -m "feat(booking): implement SQLite schema, 15-min buffer & split tariff engine"
git checkout dev
git merge --no-ff feature/booking-engine -m "Merge branch 'feature/booking-engine' into dev"

git checkout -b feature/ui-and-admin
git add app.py templates/ static/ tests/
git commit -m "feat(ui-admin): add responsive booking UI, admin dashboard & pytest suite"
git checkout dev
git merge --no-ff feature/ui-and-admin -m "Merge branch 'feature/ui-and-admin' into dev"

git checkout main
git merge --no-ff dev -m "Release v1.0.0: Code Freeze & MVP ready for Lab 8 Defense"
git tag -a v1.0.0 -m "CueBook MVP v1.0.0 Release"
git log --oneline --graph --all
