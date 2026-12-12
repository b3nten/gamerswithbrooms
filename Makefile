DEPLOY_HOST ?= deploy@143.198.65.17
DEPLOY_KEY ?= $(HOME)/.ssh/droplet
export DEPLOY_HOST DEPLOY_KEY

.PHONY: deploy rollback status
deploy:
	./deploy/publish

rollback status:
	ssh -o BatchMode=yes -i "$(DEPLOY_KEY)" "$(DEPLOY_HOST)" $@
