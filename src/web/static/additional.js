/* Explicit questionnaires shared by the web and Telegram; no scoring or model calls. */
(function () {
  "use strict";
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function mount(root, options) {
    var S = {
      route: "list",
      boot: null,
      dirty: false,
      busy: false,
      template: null,
      run: null,
      error: "",
      notice: "",
      offset: 0,
      filter: {},
      urls: [],
      onlyIssues: false,
      openItems: {},
      savedItems: [],
    };
    var tr = function (k) {
      return (S.boot && S.boot.texts[k]) || k;
    };
    var webRegistry = !options.mini && !options.editor;
    var registry = webRegistry
      ? window.DecimusAdditionalRegistry(root, tr)
      : null;
    if (registry) S.filter = registry.readFilter();
    S.currentURL = location.href;
    function request(body, binary) {
      var headers = {},
        form = body instanceof FormData;
      if (options.mini)
        headers["X-Telegram-Init-Data"] =
          (window.DecimusWalk.tg && window.DecimusWalk.tg.initData) || "";
      if (!form) headers["Content-Type"] = "application/json";
      return fetch(options.api, {
        method: "POST",
        headers: headers,
        body: form ? body : JSON.stringify(body),
        credentials: "same-origin",
      }).then(async function (r) {
        if (binary && r.ok) return r.blob();
        var b = await r.json().catch(function () {
          return {};
        });
        if (!r.ok) throw new Error(b.message || tr("err.failed"));
        return b;
      });
    }
    function act(body, next) {
      if (S.busy) return;
      S.busy = true;
      S.error = "";
      S.notice = "";
      message();
      buttonsBusy();
      request(body)
        .then(function (b) {
          S.busy = false;
          next(b);
        })
        .catch(function (e) {
          S.busy = false;
          S.error = e.message;
          message();
          buttonsBusy();
        });
    }
    function buttonsBusy() {
      root
        .querySelectorAll("button,input,textarea,select")
        .forEach(function (b) {
          b.disabled = S.busy;
        });
    }
    function message() {
      var p =
        root.querySelector(".extra-drawer .extra-message") ||
        root.querySelector(".extra-message");
      if (p) {
        p.textContent = S.error || S.notice || (S.dirty ? tr("unsaved") : "");
        p.className =
          "extra-message " + (S.error ? "note note--error" : "field-note");
        p.setAttribute("role", S.error ? "alert" : "status");
      }
    }
    function dirty() {
      S.dirty = true;
      S.notice = "";
      message();
    }
    function button(parent, key, fn, primary) {
      var b = el(
        "button",
        "btn " + (primary ? "btn--primary" : "btn--ghost"),
        tr(key),
      );
      b.type = "button";
      b.disabled = S.busy;
      b.addEventListener("click", fn);
      parent.appendChild(b);
      return b;
    }
    function field(parent, key, obj, name, multi, required) {
      var l = el("label", "extra-field");
      l.appendChild(
        el("span", "field-label", tr(key) + (required ? " *" : "")),
      );
      var n = el(multi ? "textarea" : "input", "input");
      n.value = obj[name] || "";
      n.maxLength = multi ? 6000 : 1000;
      n.required = !!required;
      if (multi) n.rows = 3;
      n.addEventListener("input", function () {
        obj[name] = n.value;
        dirty();
      });
      l.appendChild(n);
      parent.appendChild(l);
      return n;
    }
    function select(parent, key, value, choices, changed) {
      var l = el("label", "extra-field");
      l.appendChild(el("span", "field-label", tr(key)));
      var n = el("select", "input");
      choices.forEach(function (c) {
        var o = el("option", null, tr(c || "all"));
        o.value = c;
        o.selected = c === value;
        n.appendChild(o);
      });
      n.addEventListener("change", function () {
        changed(n.value);
      });
      l.appendChild(n);
      parent.appendChild(l);
      return n;
    }
    function leave(fn) {
      if (!S.dirty || window.confirm(tr("leave"))) {
        S.dirty = false;
        S.error = "";
        S.notice = "";
        fn();
      }
    }
    function load() {
      act({ op: "boot", editor: options.editor }, function (b) {
        S.boot = b;
        S.route = "list";
        var id = new URLSearchParams(location.search).get("additional_run");
        if (registry) {
          S.boot.runs = [];
          render();
          listRuns(function () {
            if (id) openRun(id, false);
            else render();
          });
          return;
        }
        if (id) {
          act({ op: "run", id: id }, function (v) {
            S.run = v.run;
            S.route = "run";
            render();
          });
        } else render();
      });
    }
    function reloadTemplates(id) {
      act({ op: "boot", editor: options.editor }, function (b) {
        S.boot = b;
        S.template = b.templates.find(function (t) {
          return t.id === id;
        });
        S.savedItems = S.template.definition.groups.flatMap(function (g) {
          return g.items.map(function (i) {
            return i.id;
          });
        });
        S.dirty = false;
        S.notice = tr("saved");
        render();
      });
    }
    function setLocation(id, push) {
      var url = registry.locationFor(S.filter, id);
      history[push ? "pushState" : "replaceState"](null, "", url);
      S.currentURL = url.href;
    }
    function openRun(id, push) {
      leave(function () {
        act({ op: "run", id: id }, function (b) {
          S.run = b.run;
          S.route = "run";
          S.onlyIssues = false;
          if (registry) setLocation(id, push !== false);
          render();
        });
      });
    }
    function goList(push) {
      leave(function () {
        if (registry) {
          S.restoreFocus = S.run && S.run.id;
          S.run = null;
          S.route = "list";
          setLocation(null, push !== false);
          listRuns();
          return;
        }
        S.route = "list";
        var url = new URL(location.href);
        url.searchParams.delete("additional_run");
        history.replaceState(null, "", url);
        load();
      });
    }
    function image(parent, id, label) {
      var link = el("a", "extra-image"),
        img = el("img");
      img.alt = label;
      img.loading = "lazy";
      link.target = "_blank";
      link.rel = "noopener";
      link.appendChild(img);
      parent.appendChild(link);
      if (!options.mini) {
        link.href = options.image.replace("ASSET", id);
        img.src = link.href;
        return;
      }
      var epoch = S.epoch;
      request({ op: "image", id: id }, true)
        .then(function (blob) {
          if (epoch !== S.epoch) return;
          var url = URL.createObjectURL(blob);
          S.urls.push(url);
          img.src = url;
          link.href = url;
        })
        .catch(function () {
          link.textContent = tr("err.image");
        });
    }
    function gallery(parent, ids, label, remove) {
      var box = el("div", "extra-images");
      var loaded = false;
      function fill() {
        if (loaded) return;
        loaded = true;
        ids.forEach(function (id, index) {
          var cell = el("div");
          image(cell, id, label);
          if (remove)
            button(cell, "remove", function () {
              remove(index);
            });
          box.appendChild(cell);
        });
      }
      parent.appendChild(box);
      if (parent.tagName === "DETAILS" && !parent.open) {
        parent.addEventListener("toggle", function () {
          if (parent.open) fill();
        });
      } else fill();
    }
    function upload(parent, item, reference) {
      var label = el("label", "extra-field"),
        inp = el("input", "input");
      label.appendChild(
        el("span", "field-label", tr(reference ? "references" : "photos")),
      );
      inp.type = "file";
      inp.accept = "image/jpeg,image/png,image/webp";
      label.appendChild(inp);
      parent.appendChild(label);
      inp.addEventListener("change", function () {
        if (!inp.files.length) return;
        if (reference && S.dirty && !S.savedItems.includes(item.id)) {
          S.error = tr("upload_first");
          message();
          return;
        }
        var file = inp.files[0];
        var target = reference
          ? item.references
          : (S.run.answers[item.id] || (S.run.answers[item.id] = {})).photos;
        if (!target) {
          target = [];
          S.run.answers[item.id].photos = target;
        }
        if (target.length >= 16 || file.size > 10 * 1024 * 1024) {
          S.error = tr("err.image");
          message();
          return;
        }
        var data = new FormData();
        data.set("op", reference ? "reference" : "photo");
        data.set("id", reference ? S.template.id : S.run.id);
        data.set("item_id", item.id);
        data.set("file", file);
        act(data, function (b) {
          target.push(b.id);
          dirty();
          render();
        });
      });
    }
    function moveButtons(parent, array, index) {
      var row = el("div", "row");
      button(row, "up", function () {
        if (index) {
          var v = array.splice(index, 1)[0];
          array.splice(index - 1, 0, v);
          dirty();
          render();
        }
      });
      button(row, "down", function () {
        if (index < array.length - 1) {
          var v = array.splice(index, 1)[0];
          array.splice(index + 1, 0, v);
          dirty();
          render();
        }
      });
      button(row, "remove", function () {
        if (window.confirm(tr("remove_confirm"))) {
          array.splice(index, 1);
          dirty();
          render();
        }
      });
      parent.appendChild(row);
    }
    function newId() {
      return "q_" + crypto.randomUUID().replaceAll("-", "");
    }
    function editor() {
      var t = S.template,
        spec = t.definition;
      field(root, "name", spec, "title", false, true).maxLength = 200;
      field(root, "description", spec, "description", true);
      field(root, "context_label", spec, "context_label", false).maxLength =
        100;
      spec.groups.forEach(function (g, gi) {
        var card = el("section", "ov-card extra-group");
        field(card, "group", g, "title", false, true).maxLength = 200;
        moveButtons(card, spec.groups, gi);
        g.items.forEach(function (item, ii) {
          var box = el("details", "extra-item");
          box.open = S.openItems[item.id] || !item.title;
          box.addEventListener("toggle", function () {
            S.openItems[item.id] = box.open;
          });
          box.appendChild(el("summary", null, item.title || tr("question")));
          field(box, "question", item, "title", true, true);
          select(
            box,
            "kind",
            item.kind,
            ["status", "text", "number"],
            function (v) {
              item.kind = v;
              dirty();
            },
          );
          var label = el("label", "row"),
            check = el("input");
          check.type = "checkbox";
          check.checked = item.required;
          check.addEventListener("change", function () {
            item.required = check.checked;
            dirty();
          });
          label.append(check, el("span", null, tr("required")));
          box.appendChild(label);
          field(box, "hint", item, "hint", true);
          field(box, "example", item, "example", true);
          gallery(box, item.references, tr("references"), function (index) {
            item.references.splice(index, 1);
            dirty();
            render();
          });
          if (t.id) upload(box, item, true);
          else box.appendChild(el("p", "field-note", tr("upload_first")));
          moveButtons(box, g.items, ii);
          card.appendChild(box);
        });
        button(card, "add_item", function () {
          g.items.push({
            id: newId(),
            title: "",
            hint: "",
            example: "",
            kind: "status",
            required: true,
            references: [],
          });
          dirty();
          render();
        });
        root.appendChild(card);
      });
      button(root, "add_group", function () {
        spec.groups.push({ title: "", items: [] });
        dirty();
        render();
      });
      var bar = el("div", "extra-bar");
      button(
        bar,
        "save",
        function () {
          act(
            { op: "edit", id: t.id, revision: t.revision, definition: spec },
            function (b) {
              reloadTemplates(b.id);
            },
          );
        },
        true,
      );
      if (t.id) {
        button(bar, "publish", function () {
          if (S.dirty) {
            S.error = tr("unsaved");
            message();
            return;
          }
          if (window.confirm(tr("publish_confirm")))
            act({ op: "publish", id: t.id, revision: t.revision }, function () {
              reloadTemplates(t.id);
            });
        });
        if (t.published_revision && !t.archived)
          button(bar, "archive", function () {
            act({ op: "archive", id: t.id, revision: t.revision }, function () {
              reloadTemplates(t.id);
            });
          });
      }
      root.insertBefore(bar, root.querySelector(".extra-message").nextSibling);
    }
    function answered(item, row) {
      return row && (row.status || (item.kind !== "status" && row.value));
    }
    function runScreen() {
      var url = registry
        ? registry.locationFor(S.filter, S.run.id)
        : new URL(location.href);
      url.searchParams.set("additional_run", S.run.id);
      if (options.mini) url.searchParams.set("screen", "additional");
      history.replaceState(null, "", url);
      S.currentURL = url.href;
      var r = S.run,
        frozen = !!r.finished_at,
        own = r.author_id === S.boot.actor && S.boot.conduct,
        editable = own && !frozen;
      if (!registry) root.appendChild(el("h2", null, r.definition.title));
      root.appendChild(
        el(
          "p",
          "field-note",
          [r.subject, r.context, r.integration, r.author_name]
            .filter(Boolean)
            .join(" · "),
        ),
      );
      root.appendChild(
        el(
          "p",
          null,
          tr(frozen ? "finished" : "running") +
            " · " +
            new Date(frozen ? r.finished_at : r.started_at).toLocaleString(
              S.boot.lang,
            ),
        ),
      );
      var count = 0,
        total = 0;
      r.definition.groups.forEach(function (g) {
        g.items.forEach(function (i) {
          total++;
          if (answered(i, r.answers[i.id])) count++;
        });
      });
      root.appendChild(
        el(
          "p",
          "extra-progress",
          tr("progress") + ": " + count + " / " + total,
        ),
      );
      var only = el("label", "row"),
        cb = el("input");
      cb.type = "checkbox";
      cb.checked = S.onlyIssues;
      cb.addEventListener("change", function () {
        S.onlyIssues = cb.checked;
        render();
      });
      only.append(cb, el("span", null, tr("only_issues")));
      root.appendChild(only);
      r.definition.groups.forEach(function (g) {
        var group = el("section", "ov-card extra-group");
        group.appendChild(el("h3", "ov-card__title", g.title));
        g.items.forEach(function (item) {
          var a =
            r.answers[item.id] ||
            (r.answers[item.id] = {
              status: "",
              value: "",
              comment: "",
              photos: [],
            });
          if (
            S.onlyIssues &&
            a.status !== "issue" &&
            a.status !== "not_checked" &&
            a.status !== "na"
          )
            return;
          var box = el("details", "extra-item");
          box.dataset.item = item.id;
          box.open = !!S.openItems[item.id];
          box.addEventListener("toggle", function () {
            S.openItems[item.id] = box.open;
          });
          var heading = el("summary");
          heading.append(
            el("span", null, item.title + (item.required ? " *" : "")),
            el(
              "span",
              "tag",
              tr(
                a.status ||
                  (item.kind !== "status" && a.value ? "saved" : "unanswered"),
              ),
            ),
          );
          box.appendChild(heading);
          if (item.hint || item.example || item.references.length) {
            var details = el("details", "extra-guidance");
            details.appendChild(el("summary", null, tr("reference")));
            if (item.hint) details.appendChild(el("p", "extra-pre", item.hint));
            if (item.example) {
              details.appendChild(el("strong", null, tr("example")));
              details.appendChild(el("p", "extra-pre", item.example));
            }
            gallery(details, item.references, tr("references"));
            box.appendChild(details);
          }
          if (editable) {
            var choices = el("div", "row extra-choices");
            ["ok", "issue", "not_checked", "na"].forEach(function (status) {
              var b = button(choices, status, function () {
                a.status = a.status === status ? "" : status;
                dirty();
                render();
              });
              b.classList.toggle("btn--primary", a.status === status);
              b.setAttribute("aria-pressed", String(a.status === status));
            });
            box.appendChild(choices);
            if (item.kind !== "status")
              field(
                box,
                item.kind,
                a,
                "value",
                item.kind === "text",
                item.required,
              );
            field(box, "comment", a, "comment", true).maxLength = 4000;
            gallery(box, a.photos || [], tr("photos"), function (index) {
              a.photos.splice(index, 1);
              dirty();
              render();
            });
            upload(box, item, false);
          } else {
            box.appendChild(el("p", "tag", tr(a.status || "unanswered")));
            if (a.value) box.appendChild(el("p", "extra-pre", a.value));
            if (a.comment) box.appendChild(el("p", "extra-pre", a.comment));
            gallery(box, a.photos || [], tr("photos"));
          }
          group.appendChild(box);
        });
        root.appendChild(group);
      });
      if (editable) field(root, "summary", r, "summary", true).maxLength = 4000;
      else if (r.summary) {
        root.appendChild(el("h3", null, tr("summary")));
        root.appendChild(el("p", "extra-pre", r.summary));
      }
      if (editable) {
        var bar = el("div", "extra-bar");
        function save(finish) {
          if (finish && !window.confirm(tr("finish_confirm"))) return;
          act(
            {
              op: finish ? "finish" : "save",
              id: r.id,
              revision: r.revision,
              answers: r.answers,
              summary: r.summary,
            },
            function (b) {
              S.run = b.run;
              S.dirty = false;
              S.notice = tr("saved");
              if (registry && finish)
                listRuns(function () {
                  S.notice = tr("saved");
                  render();
                });
              else render();
            },
          );
        }
        button(
          bar,
          "save",
          function () {
            save(false);
          },
          true,
        );
        button(bar, "finish", function () {
          save(true);
        });
        root.insertBefore(
          bar,
          root.querySelector(".extra-message").nextSibling,
        );
      }
    }
    function launch(t) {
      leave(function () {
        S.template = t;
        S.route = "start";
        S.launch = { subject: "", context: "", integration: "" };
        render();
      });
    }
    function launchScreen() {
      var t = S.template,
        l = S.launch;
      if (!registry) root.appendChild(el("h2", null, t.definition.title));
      root.appendChild(el("p", "extra-pre", t.definition.description));
      field(root, "subject", l, "subject", false, true).maxLength = 300;
      if (t.definition.context_label) {
        var input = field(root, "context_label", l, "context", false, true);
        input.previousSibling.textContent = t.definition.context_label + " *";
        input.maxLength = 300;
        field(root, "integration", l, "integration", false).maxLength = 300;
      }
      button(
        root,
        "start",
        function () {
          act(
            {
              op: "start",
              template_id: t.id,
              subject: l.subject,
              context: l.context,
              integration: l.integration,
            },
            function (b) {
              S.run = b.run;
              S.route = "run";
              S.dirty = false;
              render();
            },
          );
        },
        true,
      );
    }
    function list() {
      root.appendChild(el("p", "field-note", tr("scope")));
      if (options.editor && S.boot.manage)
        button(
          root,
          "new",
          function () {
            S.template = {
              definition: {
                title: "",
                description: "",
                context_label: "",
                groups: [],
              },
            };
            S.route = "editor";
            render();
          },
          true,
        );
      S.boot.templates.forEach(function (t) {
        var row = el("section", "ov-card extra-template");
        row.appendChild(el("h2", "ov-card__title", t.definition.title));
        row.appendChild(el("p", "extra-pre", t.definition.description));
        if (options.editor) {
          row.appendChild(
            el(
              "span",
              "tag",
              tr(
                t.archived
                  ? "archived"
                  : t.published_revision === t.revision
                    ? "published"
                    : "draft",
              ),
            ),
          );
          button(row, "open", function () {
            S.template = JSON.parse(JSON.stringify(t));
            S.savedItems = t.definition.groups.flatMap(function (g) {
              return g.items.map(function (i) {
                return i.id;
              });
            });
            S.route = "editor";
            render();
          });
        } else if (S.boot.conduct)
          button(
            row,
            "start",
            function () {
              launch(t);
            },
            true,
          );
        root.appendChild(row);
      });
      if (!options.editor) {
        root.appendChild(el("h2", null, tr("results")));
        var filters = el("div", "row");
        var search = field(filters, "search", S.filter, "q", false);
        search.addEventListener("input", function () {
          S.dirty = false;
        });
        select(
          filters,
          "status",
          S.filter.status || "",
          ["", "running", "finished"],
          function (v) {
            S.filter.status = v;
            S.offset = 0;
            listRuns();
          },
        );
        button(filters, "open", function () {
          S.offset = 0;
          listRuns();
        });
        root.appendChild(filters);
        if (!S.boot.runs.length) root.appendChild(el("p", null, tr("empty")));
        S.boot.runs.forEach(function (r) {
          var row = el("section", "ov-card extra-template");
          row.appendChild(el("h3", "ov-card__title", r.title));
          row.appendChild(
            el(
              "p",
              null,
              [r.subject, r.context, r.author_name].filter(Boolean).join(" · "),
            ),
          );
          row.appendChild(
            el(
              "p",
              "field-note",
              tr(r.finished_at ? "finished" : "running") +
                " · " +
                new Date(r.started_at).toLocaleDateString(S.boot.lang),
            ),
          );
          button(
            row,
            !r.finished_at && r.author_id === S.boot.actor && S.boot.conduct
              ? "continue"
              : "open",
            function () {
              openRun(r.id);
            },
          );
          root.appendChild(row);
        });
        if (S.offset)
          button(root, "previous", function () {
            S.offset -= 50;
            listRuns();
          });
        if (S.boot.runs.length === 50)
          button(root, "more", function () {
            S.offset += 50;
            listRuns();
          });
      }
    }
    function listRuns(after) {
      act(
        {
          op: "list",
          q: S.filter.q || "",
          status: S.filter.status || "",
          offset: S.offset,
          template_id: S.filter.template_id || "",
          date_from: S.filter.date_from || "",
          date_to: S.filter.date_to || "",
        },
        function (b) {
          S.boot.runs = b.runs;
          if (after) after();
          else render();
        },
      );
    }
    function render() {
      if (registry) registry.remember();
      S.epoch = (S.epoch || 0) + 1;
      S.urls.forEach(URL.revokeObjectURL);
      S.urls = [];
      root.replaceChildren();
      root.classList.add("extra-app");
      root.classList.toggle("extra-app--registry", webRegistry);
      if (!S.boot) {
        root.appendChild(el("p", null, "…"));
        root.appendChild(el("p", "extra-message"));
        message();
        return;
      }
      if (registry) {
        var actions = {
          open: openRun,
          close: function () {
            goList();
          },
          launch: launch,
          start: function () {
            var chosen = S.boot.templates.find(function (t) {
              return t.id === S.filter.template_id;
            });
            if (chosen || S.boot.templates.length === 1)
              launch(chosen || S.boot.templates[0]);
            else {
              S.route = "choose";
              render();
            }
          },
          filter: function (filter) {
            S.filter = filter;
            S.offset = 0;
            setLocation(null, true);
            listRuns();
          },
          page: function (delta) {
            S.offset += delta;
            listRuns();
          },
        };
        registry.renderList(S, actions);
        registry.drawer(S, actions, function (body) {
          var pageRoot = root;
          root = body;
          root.appendChild(el("p", "extra-message"));
          if (S.route === "run") runScreen();
          else launchScreen();
          root = pageRoot;
        });
        if (S.route === "list" && S.restoreFocus) {
          var focus = root.querySelector(
            '[data-run="' + CSS.escape(S.restoreFocus) + '"]',
          );
          if (focus) focus.focus({ preventScroll: true });
          S.restoreFocus = null;
        }
        message();
        buttonsBusy();
        return;
      }
      if (S.route !== "list") button(root, "back", goList);
      root.appendChild(el("p", "extra-message"));
      if (S.route === "editor") editor();
      else if (S.route === "run") runScreen();
      else if (S.route === "start") launchScreen();
      else list();
      message();
    }
    window.addEventListener("beforeunload", function (e) {
      if (S.dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
    if (registry)
      window.addEventListener("popstate", function () {
        if (S.busy || (S.dirty && !window.confirm(tr("leave")))) {
          history.pushState(null, "", S.currentURL);
          return;
        }
        S.dirty = false;
        S.error = "";
        S.notice = "";
        S.filter = registry.readFilter();
        S.offset = 0;
        var id = new URLSearchParams(location.search).get("additional_run");
        S.route = "list";
        S.run = null;
        listRuns(function () {
          if (id) openRun(id, false);
          else render();
        });
      });
    var api = {
      render: function (target) {
        root = target;
        render();
      },
      canLeave: function () {
        return !S.dirty || window.confirm(tr("leave"));
      },
    };
    render();
    load();
    return api;
  }
  var standalone = document.getElementById("additional-app");
  if (standalone)
    mount(standalone, {
      api: standalone.dataset.api,
      image: standalone.dataset.image,
      editor: standalone.dataset.editor === "1",
    });
  var W = window.DecimusWalk;
  if (W) {
    var instance;
    W.additional = {
      render: function (root) {
        if (!instance)
          instance = mount(root, {
            api: document.getElementById("walk").dataset.additional,
            mini: true,
          });
        else instance.render(root);
      },
      canLeave: function () {
        return !instance || instance.canLeave();
      },
    };
  }
})();
