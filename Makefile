.PHONY: test summary dashboard serve check
test:
	python3 -m unittest discover -s tests -v
summary:
	python3 -m career_intelligence summary
dashboard:
	python3 -m career_intelligence dashboard
serve:
	python3 -m career_intelligence serve
check:
	python3 -m career_intelligence check
