# ADR 0003 · Keep collection local and model infrastructure offline

Accepted for [#25](https://github.com/telicoscience/devops-lab-python-flask/issues/25). The owner sets a hard limit of zero new AWS spend. Keep the existing Vercel web application and Atlas database unchanged. Keep the synthetic replay available even without storage. No new hosting, hosted worker, scheduler, AWS account integration or recurring jobs.

| Option | Collection owner | Cost exposure | Decision |
| --- | --- | --- | --- |
| Current web + isolated [reference lab](../ux/reference.md) | Maintainer starts a single in-process fixture on demand | Local machine time, existing hosting terms unchanged | Selected |
| Vercel + Atlas + external worker | One worker outside the request lifecycle | Always-on compute, network, storage and retention | Deferred |
| ECS Fargate + existing Atlas | One scheduler in the worker service, web replicas never schedule | Two tasks, ingress, outbound network, IPv4, images, logs and secrets | Offline comparison only |

Two aliases at 60 seconds imply up to 2,880 scheduled requests per aligned day and 86,400 per 30 days. At five minutes that falls to 576 per day. Each worker probe limits body reads to 64 KiB. At one minute the 30-day response body ceiling is about 5.27 GiB before overhead. These are capacity bounds. The local lab creates just seven windows per alias using injected transport. It stops sampling after setup. An empty hosted dashboard is legitimate. Readiness is a ping, separate from the disposable persistence drill.

One maintainer owns start, stop and cleanup. Do not combine a timer and an independent worker for one catalog. Keep web requests passive. The existing lease protects retries. Sharing the observed database can obscure outages, so the reference test uses a separate in-memory observer.

## State and access

Separate root directories for lab and comparison. Local modules and an exact CLI pin, zero providers or remote modules. There is no provider lock file because there are no plugins. Use only ephemeral initialization and in-memory plan tests. No values from a production environment belong in this project. Any future remote state proposal requires new approval, separate encrypted keys and storage per environment, versioning, lock enforcement, least-privilege readers/writers and recovery drills. Only secret references may appear in such a design.

Revert documentation or remove the local lab workspace to roll back the model. Keep AWS publication disabled. No migration, hosted data cleanup or cloud teardown is necessary.
