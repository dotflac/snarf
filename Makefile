.PHONY: install uninstall

install:
	mkdir -p ~/.config/systemd/user/
	ln -sf $(PWD)/snarf.service ~/.config/systemd/user/snarf.service
	systemctl --user daemon-reload
	systemctl --user enable --now snarf.service

uninstall:
	systemctl --user disable --now snarf.service
	rm ~/.config/systemd/user/snarf.service
	systemctl --user daemon-reload
