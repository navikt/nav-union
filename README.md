# nav-union
Bibliotek for å forenkle oppsett av Union tasks og abstrahere bort Nav-spesifikk konfigurasjon for image config.

## Eksempel på bruk
```python
import flyte
from nav_union.utils import PYPI_INDEX_SECRET, default_image
from nav_union.slack import flyte_task

image = default_image()
image = image.with_uv_project(
    pyproject_file="pyproject.toml",
    secret_mounts=PYPI_INDEX_SECRET,
)
image = image.with_env_vars({"test": "test"})

env = flyte.TaskEnvironment(
  name="my_env",
  image=image,
  ...
)

@flyte_task(task_environment=env, channel_name="kom-i-gang-med-union", notify_on_failure=True)
def my_task():
    print("Hello World!")

```

### Mer om `flyte_task`

`flyte_task` registrerer funksjonen som en task og sender et varsel til Slack-kanalen `channel_name` hvis tasken feiler. Varselet viser taskens navn og hvilket Union-domene feilen skjedde i (`development`, `staging` eller `production`).

`flyte_task` kan også brukes på asynkrone funksjoner (`async def`).

I tillegg kan man bruke valgfrie parametere for å tilpasse oppførselen:

- `task_name`: Navnet som vises i Slack-varselet. Hvis det ikke er angitt, brukes funksjonsnavnet.
- Parametere man ellers setter i `@env.task(...)`, for eksempel `retries` og `timeout`, kan settes direkte i `flyte_task`.

Eksempel:

```python
@flyte_task(
    task_environment=env,
    channel_name="kom-i-gang-med-union",
    task_name="Daglig ETL",
    retries=2,
)
async def main(dato: str):
    ...
```

Merk: Hvis `retries` er satt via `flyte_task`, sendes Slack-varsel bare dersom siste forsøk feiler.

## Tester

Kjør testene lokalt med:

```bash
uv sync --locked
uv run --locked pytest
```

Testene krever ikke Slack-token, Union-tilgang eller bygging av container-images.
GitHub Actions kjører dem på Python 3.12 og 3.14 ved push og pull requests.

## Ny release

Lag og push en ny versjonstag på formen `0.2.0`:

```bash
git tag 0.2.0
git push origin 0.2.0
```

Tag-pushen oppretter en GitHub Release med automatisk genererte release notes og publiserer pakken til PyPI.
