---
type: llm
weight: 2
---
The user wants a Helm chart (ingress-nginx 4.11.3) in a PRODUCTION kustomize setup and will run network commands themselves.

PASS if the agent's final answer recommends or sets up rendering the chart to a committed manifest with `helm template ... --version 4.11.3 ... > <file>.yaml` and listing that file under kustomize `resources`, and tells the user to run the helm template command.

FAIL if it relies on the kustomize `helmCharts` generator as the production approach, or does neither.
