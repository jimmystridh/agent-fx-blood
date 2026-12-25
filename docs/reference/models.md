# `agent.models`

Layers for the providers' APIs, and how to sign in to them.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.models.AwsKeys`

Supplies the key that requests to Amazon are signed with.

```blood
pub shareable service AwsKeys { fn key() -> AwsKey fails { CredentialsError } }
```

### `agent.models.Credentials`

Supplies the bearer token for each model request, or none if the proxy adds the key.

```blood
pub shareable service Credentials { fn bearer() -> Option<str> fails { CredentialsError } }
```

### `agent.models.Embeddings`

Turns texts into numbers. The closer two texts are in meaning, also across languages, the more
their numbers point the same way.

```blood
pub shareable service Embeddings {
    /// As many numbers as asked for, for each text, or no answer at all if there is no model.
    fn embed(texts: Vec<str>, purpose: TextUse, dimensions: u64) -> Vec<Vec<f64>> fails { agent.ModelError }
}
```

### `agent.models.FileStores`

Collections of documents at OpenAI that a model can search in. See [`agent.RemoteTool`](agent.md#agentremotetool).

```blood
pub shareable service FileStores {
    fn create(name: str) -> str fails { agent.ModelError }
    /// Adds a file from [[KeptFiles.OpenAi]]. It can be found once [[FileStores.is_ready]] says so.
    fn add(store: str, data: str) fails { agent.ModelError }
    fn is_ready(store: str) -> bool fails { agent.ModelError }
    fn remove(store: str) fails { agent.ModelError }
}
```

### `agent.models.KeptFiles`

Files that are kept at the model's provider, so that a long conversation doesn't send them again with
every request.

```blood
pub shareable service KeptFiles {
    /// Sends a file, and returns what to put into the `data` of [[agent.Part]]'s `File` in place of its content.
    fn keep(name: str, media_type: str, content: Vec<u8>) -> str fails { agent.ModelError }
    /// For how many milliseconds the provider keeps it. `None` is until it's removed.
    fn keeps_ms() -> Option<u64>
    /// Deletes a file there. One that is gone already is fine.
    fn remove(data: str) fails { agent.ModelError }
}
```

## Layers

### `agent.models.AwsKeys.Fixed`

A key that is known when the program starts.

```blood
pub layer AwsKeys.Fixed(key: AwsKey): AwsKeys
```

### `agent.models.AwsKeys.FromGoogle`

Signs in to Amazon without a stored secret. The key is kept until shortly before it expires.

```blood
pub layer AwsKeys.FromGoogle(role: AwsRole): AwsKeys needs { std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Bedrock`

Any model on Amazon Bedrock, in its Converse format. `url` is plain HTTP to a local proxy that handles
TLS for `https://bedrock-runtime.REGION.amazonaws.com`. The model's name is its ID there, or that of an
inference profile, such as `eu.anthropic.claude-sonnet-5-6`.

Effort is passed on to Claude and to OpenAI's open models. Other models think as they do by default.

```blood
pub layer Bedrock(url: str, aws_region: str): agent.Model
    needs { agent.Events, AwsKeys, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Claude`

Claude on Anthropic's own API. `url` is plain HTTP to a local proxy that handles TLS and adds
the `x-api-key` header.

```blood
pub layer Claude(url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.ClaudeOnGoogle`

Claude through Google Cloud, signed in with a Google token. `models_url` ends in
`/publishers/anthropic/models` and is plain HTTP to a local proxy that handles TLS.

```blood
pub layer ClaudeOnGoogle(models_url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Credentials.AddedByProxy`

The proxy between this program and the provider adds the key, so it never enters this process.

```blood
pub layer Credentials.AddedByProxy: Credentials
```

### `agent.models.Credentials.Azure`

Signs in as the managed identity of the program, without any secret of its own. The token is kept until
shortly before it expires.

```blood
pub layer Credentials.Azure(who: AzureIdentity): Credentials needs { std.sys.Net, std.sys.Poll, std.sys.Clock, std.sys.Fs, http.HostLookup }
```

### `agent.models.Credentials.Entra`

Signs in to Azure without a stored secret: the Entra app trusts this Google service account.
The token is kept until shortly before it expires.

```blood
pub layer Credentials.Entra(app: EntraApp): Credentials needs { std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Credentials.Fixed`

A key or token that is known when the program starts. See [`Credentials.AddedByProxy`](#agentmodelscredentialsaddedbyproxy) for how to keep it
out of the program.

```blood
pub layer Credentials.Fixed(token: str): Credentials
```

### `agent.models.Credentials.Google`

The access token of the service account this runs as on Google Cloud. The metadata server keeps
it fresh, so it is asked every time. `local_token` is used instead if it isn't empty.

```blood
pub layer Credentials.Google(local_token: str): Credentials needs { std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Embeddings.Google`

Gemini's embedding models. `url` ends with `MODEL:batchEmbedContents`.

```blood
pub layer Embeddings.Google(url: str): Embeddings needs { Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Embeddings.None`

No model. Searches then go by words only.

```blood
pub layer Embeddings.None: Embeddings
```

### `agent.models.Embeddings.OpenAi`

OpenAI's embeddings API, which many other servers have too. `url` ends with `/embeddings`.

```blood
pub layer Embeddings.OpenAi(url: str, model: str): Embeddings needs { Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.FileStores.OpenAi`

Vector stores at OpenAI. `api_url` ends in `/v1`.

```blood
pub layer FileStores.OpenAi(api_url: str): FileStores needs { Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Foundry`

The models that are deployed in a Foundry project, whoever made them. `project_url` is plain HTTP to a
local proxy that handles TLS for `https://RESOURCE.services.ai.azure.com/api/projects/PROJECT`. The
model's name is that of its deployment. Sign in with [`Credentials.Entra`](#agentmodelscredentialsentra).

```blood
pub layer Foundry(project_url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.FoundryAgent`

An agent that was made in Foundry, as the one who answers. Its model, instructions and tools are those
it has there, so those of the request aren't sent. An empty `version` means the latest.

```blood
pub layer FoundryAgent(project_url: str, name: str, version: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.FoundryHostedAgent`

An agent that runs as a container in Foundry, reached through its own address there.

```blood
pub layer FoundryHostedAgent(project_url: str, name: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Gemini`

Gemini's own API on Google Cloud. `models_url` ends in `/publishers/google/models` and is plain
HTTP to a local proxy that handles TLS.

Its web search is Google's Web Grounding for Enterprise, which doesn't log what is searched for.

```blood
pub layer Gemini(models_url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.KeepingFiles`

Keeps every file of more than `above_bytes` at the provider the first time it's sent, and refers to it
after that. A file that can't be kept there, or isn't there any more, is sent as it is. The program has to
remove the files at a provider that keeps them for ever.

```blood
pub layer KeepingFiles(above_bytes: u64): agent.Model needs { agent.Model, KeptFiles, std.sys.Clock }
```

### `agent.models.KeptFiles.Claude`

Files at Anthropic, which keeps them until they are removed. `api_url` is plain HTTP to a local proxy
that adds the key, for `https://api.anthropic.com/v1`.

```blood
pub layer KeptFiles.Claude(api_url: str): KeptFiles needs { Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.KeptFiles.OpenAi`

Files at OpenAI, or in Azure or Foundry in the same format. `api_url` is plain HTTP to a local proxy
for `https://api.openai.com/v1`. They are deleted after `keep_hours`, between 1 and 720.

```blood
pub layer KeptFiles.OpenAi(api_url: str, keep_hours: u64): KeptFiles needs { Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.Mistral`

Mistral's own API. `url` is plain HTTP to a local proxy that handles TLS and adds the key for
`https://api.mistral.ai/v1/chat/completions`.

```blood
pub layer Mistral(url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.OpenAiChat`

The OpenAI Chat Completions format, also spoken by Gemini on Google Cloud. `url` is plain HTTP
to a local proxy that handles TLS.

```blood
pub layer OpenAiChat(url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.models.OpenAiResponses`

The OpenAI Responses format, on OpenAI or Azure. Nothing is stored at the provider: every
request carries the whole conversation. `url` is plain HTTP to a local proxy that handles TLS.

```blood
pub layer OpenAiResponses(url: str): agent.Model
    needs { agent.Events, Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

## Types

### `agent.models.AwsKey`

A key for Amazon's services. Short-lived ones have a `session`.

```blood
pub struct AwsKey { id: str, secret: str, session: str = "" }
```

### `agent.models.AwsRole`

Where to trade a Google identity for a short-lived key. `role` is the ARN of a role that trusts this
Google service account, and `sts_url` is plain HTTP to a local proxy for `https://sts.REGION.amazonaws.com`.

```blood
pub struct AwsRole { role: str, sts_url: str, audience: str = "sts.amazonaws.com", identity_url: str = "http://169.254.169.254/computeMetadata/v1/instance/service-accounts/default/identity" }
```

### `agent.models.AzureIdentity`

How a program that runs in Azure proves who it is, from the variables that Azure sets for it: `endpoint` and
`header` are `IDENTITY_ENDPOINT` and `IDENTITY_HEADER`, or `MSI_ENDPOINT` and `MSI_SECRET` with `is_older`.
With `token_file`, the program is trusted by `app` for a token that is kept in that file. With none of
them, it asks the machine it runs on. `client` picks one of several identities.

```blood
pub struct AzureIdentity { endpoint: str = "", header: str = "", is_older: bool = false, token_file: str = "", app: EntraApp = EntraApp { login_url: "", tenant: "", client: "" }, client: str = "", resource: str = "https://ai.azure.com", machine_url: str = "http://169.254.169.254/metadata/identity/oauth2/token" }
```

### `agent.models.CredentialsError`

Why there is no key or token to sign in with.

```blood
pub struct CredentialsError { why: str }
```

### `agent.models.EntraApp`

Where to trade a Google identity for an Entra token. `login_url` is plain HTTP to a local proxy
for `https://login.microsoftonline.com`.

```blood
pub struct EntraApp { login_url: str, tenant: str, client: str, scope: str = "https://ai.azure.com/.default", identity_url: str = "http://169.254.169.254/computeMetadata/v1/instance/service-accounts/default/identity" }
```

### `agent.models.TextUse`

Some models place a question near the texts that answer it, if they are told which is which.

```blood
pub enum TextUse { Question, Passage { title: str } }
```

## Constants

### `agent.models.FOUNDRY_SCOPE`

What a request to Azure AI Foundry needs a token for. Goes into [`EntraApp`](#agentmodelsentraapp)'s `scope`.

```blood
pub const FOUNDRY_SCOPE: str = "https://ai.azure.com/.default"
```
