# Makefile for the skills that claude.ai and Claude Desktop take as uploads

DIST_DIR   ?= dist
DIST_SKILL  = $(DIST_DIR)/skill

SKILLS = cv-analyst cv-tailoring

.PHONY: build-skill clean

# Package skills as zips for claude.ai (Settings > Features > Add Skill)
build-skill:
	mkdir -p $(DIST_SKILL)
	@for skill in $(SKILLS); do \
		cd plugins/cv/skills/$$skill && zip -r $(CURDIR)/$(DIST_SKILL)/$$skill.zip SKILL.md references/ && cd $(CURDIR); \
	done

clean:
	rm -rf $(DIST_DIR)/
