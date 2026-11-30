# Exemples de requetes (endpoints documentes dans le cookbook SysON)

Remplacer `http://localhost:8080`, `PID` (id du projet) et `EID` (id d'un element).
Swagger de ton instance : `http://localhost:8080/swagger-ui/index.html` (source de verite).

```bash
# Projets
curl -s http://localhost:8080/api/rest/projects

# Commits du projet (un seul, d'id identique au projet selon la doc)
curl -s http://localhost:8080/api/rest/projects/PID/commits

# Tous les elements du modele (liste plate)
curl -s http://localhost:8080/api/rest/projects/PID/commits/PID/elements

# Un element
curl -s http://localhost:8080/api/rest/projects/PID/commits/PID/elements/EID

# Si l'instance exige un jeton (a verifier)
curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8080/api/rest/projects
```

Equivalent Python :

```python
from api.client import SysonClient
from config.settings import Settings
c = SysonClient(Settings(base_url="http://localhost:8080"))
projects = c.list_projects()
elements = c.list_elements(projects[0]["@id"])
```
