# Deploy to Cloud Run

How to run the assistant, or an application of your own, on Google Cloud, and let people in.

[Set up the project](#set-up-the-project) · [Deploy it](#deploy-it) · [Give people access](#give-people-access) · [Going back](#going-back) · [What it costs](#what-it-costs) · [Cloud Run settings](#cloud-run-settings) · [Sign-in](#sign-in) · [Hosting in Microsoft Foundry](#hosting-in-microsoft-foundry)

## Set up the project

Once, in a Google Cloud project with billing. The commands follow what set up the project that the assistant runs in. They haven't been run again from the beginning in a new one.

```sh
PROJECT=my-project REGION=europe-north2
NUMBER=$(gcloud projects describe $PROJECT --format='value(projectNumber)')
gcloud config set project $PROJECT
gcloud services enable run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com iap.googleapis.com aiplatform.googleapis.com
```

**The server's own account,** which may use models and the database, and nothing else:

```sh
gcloud iam service-accounts create blood-agents
for role in aiplatform.user cloudsql.client cloudsql.instanceUser; do
  gcloud projects add-iam-policy-binding $PROJECT --condition=None --role=roles/$role \
    --member=serviceAccount:blood-agents@$PROJECT.iam.gserviceaccount.com
done
```

**A place for the images, and the database.** It takes some minutes to be made:

```sh
gcloud artifacts repositories create blood-agents --location=$REGION --repository-format=docker
gcloud sql instances create blood-agents --region=$REGION --database-version=POSTGRES_17 --edition=enterprise \
  --tier=db-f1-micro --storage-size=10 --storage-auto-increase --backup-start-time=02:00 \
  --database-flags=cloudsql.iam_authentication=on --ssl-mode=ENCRYPTED_ONLY
gcloud sql databases create agents --instance=blood-agents
gcloud sql users create blood-agents@$PROJECT.iam --instance=blood-agents --type=cloud_iam_service_account
```

**Let the server make its tables.** This needs `psql` and the [Cloud SQL Auth Proxy](https://docs.cloud.google.com/sql/docs/postgres/sql-proxy). The password is only used here:

```sh
gcloud sql users set-password postgres --instance=blood-agents --prompt-for-password
cloud-sql-proxy --gcloud-auth --port 5499 $PROJECT:$REGION:blood-agents &
psql -h 127.0.0.1 -p 5499 -U postgres -d agents -c "GRANT CREATE, USAGE ON SCHEMA public TO \"blood-agents@$PROJECT.iam\""
kill %1
```

**Claude** has to be [enabled for the project](models.md#claude) first. Gemini works without that.

## Deploy it

[deploy/service.yaml](../deploy/service.yaml) describes a service with three containers: the server, Caddy in front of it, and Google's proxy for the database. Put the project's ID, number and region in `deploy/settings.env`, and deploy:

```sh
cp deploy/settings.example.env deploy/settings.env     # the first time: fill it in
deploy/deploy.sh
```

This needs Docker, with about 15 GB of memory for the build, and a `gcloud` login.

After the first time, let Identity-Aware Proxy, which does the sign-in, reach the service:

```sh
gcloud run services add-iam-policy-binding blood-agents --region=$REGION --role=roles/run.invoker \
  --member=serviceAccount:service-$NUMBER@gcp-sa-iap.iam.gserviceaccount.com
```

In a project that isn't part of an organisation, Identity-Aware Proxy may first have to be turned on once in the Cloud Console. [Google's page about it](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run) has that, and how to let in people from outside your organisation.

**New versions** are deployed with the same script. Cloud Run starts the new one next to the old one, which finishes the answers it's writing. What it doesn't get done in time, the new one goes on with, so nobody loses an answer.

**An application of your own** goes into `apps/`, next to the assistant. Three things have to change:

1. Its name, in place of `assistant` after `--build-arg APP=` in `deploy/deploy.sh`.
2. The `env` of the container `server` in `deploy/service.yaml`. Keep `IAP_AUDIENCE`, `IAP_KEYS_URL` and what is about the database, and replace the assistant's settings by yours.
3. How it reaches its model. For one on Google Cloud, use the gateway's [route](server.md#the-gateway) `/model` and `agent.models.Credentials.Google("")`. For another, add a route and give the gateway the key ([The proxy](models.md#the-proxy)).

## Give people access

Nobody gets in who isn't on the list, and that includes you. Add a person, or a Google group with `group:` in place of `user:`:

```sh
gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=blood-agents \
  --project=PROJECT_ID --region=REGION \
  --role=roles/iap.httpsResourceAccessor --member=user:NAME@DOMAIN
```

## Going back

A new version only adds to the tables, and works next to the one before it during a deployment. But conversations with thoughts or code in them can't be continued by versions that don't know them. If something is wrong, deploy a correction rather than the old version.

A version without [approval](library.md#approval-by-a-person) doesn't know the status `waiting`, so conversations that wait would stay locked. End those first, with `UPDATE runs SET status = 'cancelled' WHERE status = 'waiting'`.

## What it costs

About 85 to 90 USD a month at list price, before model usage and any discounts. About 74 of that is Cloud Run (1.4 CPUs and 1.5 GiB, always on). The rest is the database, an estimate because its price in Stockholm isn't confirmed.

**Before colleagues depend on it:** choose a larger database and decide who is on the allowlist.

## Cloud Run settings

What `deploy/service.yaml` sets, and why:

| Setting | Value | Why |
|---|---|---|
| Project and region | From `deploy/settings.env`; `europe-north2` in [the tests](testing.md#what-was-found) | Stockholm, next to the database |
| Image | `linux/amd64` | Required by Cloud Run |
| Billing | Instance-based | Runs continue after a browser disconnects, so the CPU must stay on |
| Instances | 1 to 3 | At least one must be running to pick up interrupted runs. The small database allows 25 connections. |
| Server container | 1 CPU, 1 GiB | Eight people sending 9 MB files at once need 453 MB. The image sets three limits for the C library's allocator, without which the same test ran out of memory. Raise it if an MCP server is ever started as a child process. |
| Gateway and database proxy | 0.2 CPU, 256 MiB each | |
| Concurrency | 80 requests | More than the 50 active runs, to leave room for reconnects |
| Request timeout | 20 min | Must be longer than the 15-minute run limit. The default is 5. |
| Access | IAP on the service, no load balancer | Generally available since March 2026 |
| Health path | `/health` | Cloud Run reserves some paths ending in `z` |
| Database | Cloud SQL Postgres 17, `db-f1-micro` | Google gives no uptime promise for this size. Change it before colleagues depend on the service. |

## Sign-in

Access is a list of people or a Google group with the role "IAP-secured Web App User". The server reads `x-goog-iap-jwt-assertion` and checks the ES256 signature, issuer, expiry and audience (`/projects/{number}/locations/{region}/services/{name}`). The user's ID is the `sub` claim; email is only for display.

- Google's public keys are cached, and fetched again when an unknown key ID appears, at most once a minute.
- The unsigned `X-Goog-Authenticated-User-*` headers are ignored.
- For local development, `DEV_USER` replaces the check. The server refuses to start with it on Cloud Run (when `K_SERVICE` is set).
- The gateway removes cookies and `Authorization` before the server sees a request.

## Hosting in Microsoft Foundry

`apps/hosted` is a small agent that Foundry can run as a hosted agent. [deploy/foundry](../deploy/foundry/README.md) has its container and explains how to deploy it, and what it can't do.
