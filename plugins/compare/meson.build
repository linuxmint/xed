plugins_dir = get_option('libdir') / meson.project_name() / 'plugins'

i18n.merge_file(
  input: 'compare.plugin.desktop.in',
  output: 'compare.plugin',
  type: 'desktop',
  po_dir: join_paths(meson.project_source_root(), 'po'),
  install: true,
  install_dir: plugins_dir,
)

install_data(
  'compare_files.py',
  install_dir: plugins_dir,
)
