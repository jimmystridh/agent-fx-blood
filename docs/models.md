# Models

Which models agents can use, how to reach them, and what is special about each provider.

[Choosing a model](#choosing-a-model) · [The proxy](#the-proxy) · [Signing in](#signing-in) · [Gemini](#gemini) · [Claude](#claude) · [OpenAI and Azure](#openai-and-azure) · [Embeddings](#embeddings) · [What has been tested](#what-has-been-tested)

## Choosing a model

A model is a layer for `agent.Model`. Swap it, and the agent uses another provider:

| Layer | Notes |
|---|---|
| `agent.models.Gemini(url)` | Gemini's own API, for web search, running code and recordings. |
| `agent.models.OpenAiChat(url)` | Chat Completions, for Ollama, vLLM and others. Gemini on Google Cloud speaks it too, at `/v1/projects/PROJECT/locations/eu/endpoints/openapi/chat/completions`, as the model `google/gemini-3.8-flash`. |
| `agent.models.OpenAiResponses(url)` | OpenAI or Azure. We keep the history, so storage at the provider is off, and every output item goes back exactly as it came. |
| `agent.models.ClaudeOnGoogle(models_url)` | Claude through Google Cloud, with the same Google token as Gemini. |
| `agent.models.Claude(url)` | Claude on Anthropic's own API. The proxy adds the key. |
| `agent.models.Bedrock(url, region)` | Any model on Amazon Bedrock, through its Converse API. Requests are signed (SigV4) with a fixed key, or with one that AWS gives in exchange for the service account's Google identity (`AwsKeys.FromGoogle`). |
| `agent.models.Mistral(url)` | Mistral's own API. |
| `agent.models.Foundry(project)` | The models that are deployed in a Microsoft Foundry project. `FoundryAgent` and `FoundryHostedAgent` ask an agent that was made there, or runs there. |

`agent.Model.Retry` and `agent.Model.Fallback` go around any of them ([Middleware](library.md#middleware)). All settings of a request, such as `effort`, `temperature` and `max_output_tokens`, are fields of [`Config`](reference/agent.md#agentconfig).

What a provider needs back but nobody else can read, such as signed reasoning, is kept as `Opaque` with the provider's name. Other providers' parts are left out of a request, so a conversation can change model halfway.

## The proxy

Every address in the table is plain HTTP to a proxy on the same computer, which does the encryption. Blood's own TLS is unaudited, so nothing here uses it for requests. This is all that [Caddy](https://caddyserver.com) needs for OpenAI:

```
http://127.0.0.1:8081 {
	handle_path /openai/* {
		reverse_proxy https://api.openai.com {
			header_up Host {upstream_hostport}
			header_up Authorization "Bearer {$OPENAI_API_KEY}"
			flush_interval -1
		}
	}
}
```

The layer is then `agent.models.OpenAiResponses("http://127.0.0.1:8081/openai/v1/responses")`. `flush_interval -1` passes the answer on while it's written. An address on this computer, such as Ollama's, needs no proxy.

[deploy/Caddyfile](../deploy/Caddyfile) has routes for Google Cloud, OpenAI and Azure ([The gateway](server.md#the-gateway)), and [the one for Foundry](../deploy/foundry/Caddyfile) has its own. For the others, write one like the above:

| Provider | `reverse_proxy` | Key | Address for the layer |
|---|---|---|---|
| Anthropic | `https://api.anthropic.com` | `header_up x-api-key {$ANTHROPIC_API_KEY}` | `http://127.0.0.1:8081/anthropic/v1/messages` |
| Mistral | `https://api.mistral.ai` | `header_up Authorization "Bearer {$MISTRAL_API_KEY}"` | `http://127.0.0.1:8081/mistral/v1/chat/completions` |
| Amazon Bedrock | `https://bedrock-runtime.REGION.amazonaws.com` | none, since the program signs its requests | `http://127.0.0.1:8081/bedrock` |

## Signing in

Every provider's layer asks `agent.models.Credentials` for a token, and `AwsKeys` for Amazon:

| Layer | Use it when |
|---|---|
| `Credentials.AddedByProxy` | The proxy adds the key, so it's never inside your program. The best choice for providers with keys. |
| `Credentials.Fixed(token)` | You have a key or a token already |
| `Credentials.Google(local_token)` | The program runs on Google Cloud, as a service account. On your own computer, give it the output of `gcloud auth print-access-token`; elsewhere an empty text. |
| `Credentials.Entra(app)` | An Entra app trusts the program's Google service account, for models on Azure |
| `Credentials.Azure(identity)` | The program runs in Azure, with a managed identity |
| `AwsKeys.Fixed(key)`, `AwsKeys.FromGoogle(role)` | Amazon Bedrock |

## Gemini

It is used through its own API (`streamGenerateContent`) on Google Cloud's endpoint in the EU (`aiplatform.eu.rep.googleapis.com`, location `eu`), as `gemini-3.8-flash`:

- It signs in with the service account's own token from Google's metadata server, so there is no API key.
- Tool calls carry a signature in `thoughtSignature`. It is kept as `Opaque` and sent back. Without it, the next request fails with 400. Calls that another model made are sent with the value that Google has for calls without one.

## Claude

On Google Cloud, it is used through the same EU endpoint. The assistant asks for `claude-opus-5-6` and `claude-sonnet-5-6`, and falls back to `claude-opus-5-5` and `claude-sonnet-5-5`:

- Each model has to be enabled once per project on its page in Google's Model Garden, where someone accepts the terms. Until then Google answers 404.
- `claude-opus-5-6` also needs data sharing with Anthropic: `dataSharingEnabledProvider` in the model's `PublisherModelConfig`, for each location. Until then Google answers 403.
- When a model refuses a question, its stand-in is asked.
- Claude ties its reasoning to the conversation, and may refuse a request if a deployment has changed the agent's instructions or tools since. Requests therefore ask for old reasoning to be dropped in that case. Google Cloud accepts this setting only if the beta name is sent as a header.
- The instructions and earlier messages are cached by the provider. `cached_input_tokens` in the usage shows how much.

## OpenAI and Azure

[Azure takes at most 1,024 characters](https://learn.microsoft.com/azure/foundry/openai/how-to/function-calling) about a tool. In both of OpenAI's formats, a longer description is therefore cut, and the instructions have all of it.

Entra tokens for Azure models need no stored secret:

1. The server asks Google's metadata server for an ID token with audience `api://AzureADTokenExchange`.
2. It sends that as `client_assertion` to `login.microsoftonline.com/{tenant}/oauth2/v2.0/token`, and gets an Entra access token.
3. The Entra app has a federated credential with issuer `https://accounts.google.com` and the service account's numeric ID as subject.

Each worker fetches its own token when it first needs one, and renews it two minutes before it expires.

## Embeddings

`agent.models.Embeddings` turns texts into vectors, for search by meaning. `Embeddings.Google(url)` asks Google's models, `Embeddings.OpenAi(url, model)` any server in OpenAI's format, and `Embeddings.None` is for doing without.

## What has been tested

| | Stand-in checked against the provider's published types | Real model |
|---|---|---|
| Gemini on Google Cloud | recorded streams | yes |
| Claude on Google Cloud | yes, and recorded streams | yes, `claude-opus-5-5` and `claude-sonnet-5-5` |
| Gemini to Claude and back in one conversation | | yes |
| Claude on Anthropic's API | yes | no key |
| OpenAI Responses | yes | no key |
| Azure with Entra, including the token exchange and managed identities | yes | no app registration |
| Bedrock | yes, with frames and signatures from AWS's own library | no account |
| Mistral | yes | no key |
| Foundry | yes | no project |
