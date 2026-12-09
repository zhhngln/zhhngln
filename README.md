## Merged contributions

<!-- MERGED:START -->
- [longhorn/longhorn-engine #2176](https://github.com/longhorn/longhorn-engine/pull/2176): Stopped replica unmap from punching a hole in a live snapshot when an older snapshot in the same chain was marked removed but not yet purged.
- [diesel-rs/diesel #5461](https://github.com/diesel-rs/diesel/pull/5461): Forwarded `push_bind_param_value_only` in `#[derive(MultiConnection)]` so bound parameters after `sql_query().bind()` keep the correct placeholder numbering.
- [benbjohnson/litestream #1673](https://github.com/benbjohnson/litestream/pull/1673): Stopped compaction at the first TXID gap above L0 instead of passing a non-contiguous file list to the compactor.
- [bufbuild/buf #4817](https://github.com/bufbuild/buf/pull/4817): Stopped `buf lsp` from crashing or mis-detecting non-file document URIs (for example virtual editor buffers) as buf config files.
- [kando-menu/kando #1631](https://github.com/kando-menu/kando/pull/1631): Resolved Flatpak document-portal paths from the file picker to stable host filesystem paths.
- [pdm-project/pdm #4014](https://github.com/pdm-project/pdm/pull/4014): Kept existing version exclusions when pinning a requirement.
- [sqlpage/SQLPage #1614](https://github.com/sqlpage/SQLPage/pull/1614): Made dismissible alerts keyboard accessible by replacing the non-focusable close link with a labelled button.
- [Dolibarr/dolibarr #43276](https://github.com/Dolibarr/dolibarr/pull/43276): Set the supplier payment reference on the object before the `PAYMENT_SUPPLIER_CREATE` trigger so listeners see the generated reference.
<!-- MERGED:END -->

## In review

<!-- REVIEW:START -->
- [micropython/micropython #20077](https://github.com/micropython/micropython/pull/20077): Added a regression test for the btree page-split bug fixed in the berkeley-db submodule.
- [micropython/berkeley-db-1.xx #3](https://github.com/micropython/berkeley-db-1.xx/pull/3): Stopped reserving a right-page slot when a btree split inserts on the left, which corrupted the tree.
- [juicedata/juicefs #7968](https://github.com/juicedata/juicefs/pull/7968): Counted repeated slice references in single-file clone on TKV engines, which could delete a block still used by the source file.
- [yorukot/superfile #1756](https://github.com/yorukot/superfile/pull/1756): Kept directories on top when sorting by date modified.
- [ueberdosis/tiptap #8857](https://github.com/ueberdosis/tiptap/pull/8857): Let IME composition finish before enforcing the character limit.
- [wal-g/wal-g #2856](https://github.com/wal-g/wal-g/pull/2856): Parsed documented local timestamps in `delete retain --after`, which were silently ignored and could delete backups meant to be kept.
- [mamba-org/mamba #4467](https://github.com/mamba-org/mamba/pull/4467): Preserved an inherited SIGHUP ignore in `micromamba run`, which previously died on hangup.
- [newsboat/newsboat #3495](https://github.com/newsboat/newsboat/pull/3495): Fixed a use-after-free in `strprintf` when an argument is reused.
- [phpmyadmin/phpmyadmin #20666](https://github.com/phpmyadmin/phpmyadmin/pull/20666): Preserved NULL and empty binary values in SQL exports, which could be dumped as an invalid bare `0x` literal.
- [knuckleswtf/scribe #1094](https://github.com/knuckleswtf/scribe/pull/1094): Rendered Laravel `dd()` output in a sandboxed iframe to fix an XSS in Try It Out.
- [DioxusLabs/dioxus #6109](https://github.com/DioxusLabs/dioxus/pull/6109): Replaced empty marker enums from the Props derive so downstream crates no longer hit `clippy::empty_enums`.
<!-- REVIEW:END -->
