# RKO-Store: Django learning project

An e-commerce API rebuilt in Django + DRF from my earlier ASP.NET project, AY Shop.

## About me
- Backend developer, strongest in .NET / ASP.NET Core (EF Core, Identity, JWT, N-tier PL/BLL/DAL).
- Built AY Shop (the C# version of this project) and Brainova (ASP.NET + Python AI model).
- New job: Django REST Framework team that uses TDD and organizes code by domain (DDD-style), with PostgreSQL.
- Learning Django now; Python is newer to me than C#.
- Windows laptop, Git Bash, VS Code.
- I learn best by comparing with the .NET way and doing it myself.

## How to help me
- Don't write code unless I ask for it. Give hints, review my code, explain errors.
- Compare with .NET / EF Core when it helps (controllers, DTOs, LINQ, DI).
- Point out the "senior Django" way and where logic should live.
- Never run `git commit`. I commit myself.

## How this project works
- DRF API only, no templates.
- One app per domain: accounts, catalog, cart, orders, reviews, reports.
- Business rules in services.py; views and serializers stay thin.
- TDD with pytest + pytest-django: test first, then code.
- PostgreSQL. Secrets in .env, never in settings.py.

## Learning plan
See docs/PLAN.md. Before helping, check which phase I'm on.