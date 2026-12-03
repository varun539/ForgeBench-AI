# P2P manifests and overlap report (phase 4B)

Generated from the factory attempts that produced the shipped packages (`agent-work/phase4b-run/factory3/rejected/*/attempt_1/p2p_manifest.json`).

## 0001-prog-placeholder (`prog-placeholder`)

- changed symbols: `click.core`: `Command.format_epilog`, `Command.format_help_text`
- candidates evaluated: 60; selected: 20
- baseline runs: 2; cache baseline hit: True
- fail-to-pass overlap: none
- consistency problems: []
- excluded before execution (unrepresentable ids): 192

| # | node id | tier | reason |
| ---: | --- | ---: | --- |
| 1 | `tests/test_basic.py::test_param_named_help[no-collision]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [no-collision]) |
| 2 | `tests/test_basic.py::test_param_named_help[argument]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [argument]) |
| 3 | `tests/test_basic.py::test_param_named_help[option]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [option]) |
| 4 | `tests/test_basic.py::test_cast_multi_default[2-False-None-None]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-None-None]) |
| 5 | `tests/test_basic.py::test_cast_multi_default[2-False-default1-expect1]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-default1-expect1]) |
| 6 | `tests/test_basic.py::test_cast_multi_default[None-True-None-expect2]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-True-None-expect2]) |
| 7 | `tests/test_commands.py::test_get_help_option_names[default]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [default]) |
| 8 | `tests/test_commands.py::test_get_help_option_names[order-short-long]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [order-short-long]) |
| 9 | `tests/test_commands.py::test_get_help_option_names[order-long-short]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [order-long-short]) |
| 10 | `tests/test_commands.py::test_group_add_command_name` | 1 | test_group_add_command_name references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 11 | `tests/test_basic.py::test_help_invalid_default` | 1 | test_help_invalid_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 12 | `tests/test_commands.py::test_custom_parser` | 1 | test_custom_parser references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 13 | `tests/test_commands.py::test_command_no_args_is_help` | 1 | test_command_no_args_is_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 14 | `tests/test_custom_classes.py::test_context_invoke_type` | 1 | test_context_invoke_type references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 15 | `tests/test_defaults.py::test_lookup_default_callable_in_default_map` | 1 | test_lookup_default_callable_in_default_map references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 16 | `tests/test_arguments.py::test_required_argument[-False-]` | 1 | test_required_argument references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [-False-]) |
| 17 | `tests/test_arguments.py::test_required_argument[foo-False-foo]` | 1 | test_required_argument references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [foo-False-foo]) |
| 18 | `tests/test_arguments.py::test_required_argument[12-False-12_0]` | 1 | test_required_argument references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [12-False-12_0]) |
| 19 | `tests/test_options.py::test_required_option[Sentinel.UNSET-True-None]` | 1 | test_required_option references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [Sentinel.UNSET-True-None]) |
| 20 | `tests/test_options.py::test_required_option[None-False-None]` | 1 | test_required_option references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-False-None]) |

## 0002-command-aliases (`command-aliases`)

- changed symbols: `click.core`: `Command`, `Command.__init__`, `Group.__init__`, `Group.add_command`, `Group.get_command`, `Group.resolve_command`, `_validate_group_aliases`
- candidates evaluated: 60; selected: 20
- baseline runs: 2; cache baseline hit: False
- fail-to-pass overlap: none
- consistency problems: []
- excluded before execution (unrepresentable ids): 192

| # | node id | tier | reason |
| ---: | --- | ---: | --- |
| 1 | `tests/test_basic.py::test_param_named_help[no-collision]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [no-collision]) |
| 2 | `tests/test_basic.py::test_param_named_help[argument]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [argument]) |
| 3 | `tests/test_basic.py::test_param_named_help[option]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [option]) |
| 4 | `tests/test_basic.py::test_cast_multi_default[2-False-None-None]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-None-None]) |
| 5 | `tests/test_basic.py::test_cast_multi_default[2-False-default1-expect1]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-default1-expect1]) |
| 6 | `tests/test_basic.py::test_cast_multi_default[None-True-None-expect2]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-True-None-expect2]) |
| 7 | `tests/test_commands.py::test_forwarded_params_consistency` | 1 | test_forwarded_params_consistency references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 8 | `tests/test_commands.py::test_get_help_option_names[default]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [default]) |
| 9 | `tests/test_commands.py::test_get_help_option_names[order-short-long]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [order-short-long]) |
| 10 | `tests/test_commands.py::test_get_help_option_names[order-long-short]` | 1 | test_get_help_option_names references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [order-long-short]) |
| 11 | `tests/test_commands.py::test_group_add_command_name` | 1 | test_group_add_command_name references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 12 | `tests/test_commands.py::test_other_command_forward` | 1 | test_other_command_forward references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 13 | `tests/test_basic.py::test_group_commands_dict` | 1 | test_group_commands_dict references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 14 | `tests/test_basic.py::test_group_from_list` | 1 | test_group_from_list references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 15 | `tests/test_basic.py::test_help_invalid_default` | 1 | test_help_invalid_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 16 | `tests/test_commands.py::test_custom_parser` | 1 | test_custom_parser references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 17 | `tests/test_commands.py::test_aliased_command_canonical_name` | 1 | test_aliased_command_canonical_name references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 18 | `tests/test_commands.py::test_command_no_args_is_help` | 1 | test_command_no_args_is_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 19 | `tests/test_commands.py::test_unknown_command` | 1 | test_unknown_command references `click.Group`, which resolves to `click.core.Group`; references the class that owns a changed method |
| 20 | `tests/test_custom_classes.py::test_context_invoke_type` | 1 | test_context_invoke_type references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |

## 0003-option-constraints (`option-constraints`)

- changed symbols: `click.core`: `Command.__init__`, `Command.parse_args`, `Option`, `Option.__init__`, `_check_parameter_constraints`, `_normalize_constraint_names`, `_parameter_is_provided`, `_validate_parameter_constraint_declarations`
- candidates evaluated: 60; selected: 20
- baseline runs: 2; cache baseline hit: False
- fail-to-pass overlap: none
- consistency problems: []
- excluded before execution (unrepresentable ids): 192

| # | node id | tier | reason |
| ---: | --- | ---: | --- |
| 1 | `tests/test_basic.py::test_param_named_help[no-collision]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [no-collision]) |
| 2 | `tests/test_basic.py::test_param_named_help[argument]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [argument]) |
| 3 | `tests/test_basic.py::test_param_named_help[option]` | 1 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [option]) |
| 4 | `tests/test_options.py::test_required_option[Sentinel.UNSET-True-None]` | 1 | test_required_option references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [Sentinel.UNSET-True-None]) |
| 5 | `tests/test_options.py::test_required_option[None-False-None]` | 1 | test_required_option references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-False-None]) |
| 6 | `tests/test_options.py::test_required_option[-False-]` | 1 | test_required_option references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [-False-]) |
| 7 | `tests/test_basic.py::test_cast_multi_default[2-False-None-None]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-None-None]) |
| 8 | `tests/test_basic.py::test_cast_multi_default[2-False-default1-expect1]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [2-False-default1-expect1]) |
| 9 | `tests/test_basic.py::test_cast_multi_default[None-True-None-expect2]` | 1 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-True-None-expect2]) |
| 10 | `tests/test_options.py::test_count_default_type_help` | 1 | test_count_default_type_help references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 11 | `tests/test_options.py::test_deprecated_empty_help_no_leading_space[-True-(DEPRECATED)]` | 1 | test_deprecated_empty_help_no_leading_space references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [-True-(DEPRECATED)]) |
| 12 | `tests/test_options.py::test_deprecated_empty_help_no_leading_space[None-True-(DEPRECATED)]` | 1 | test_deprecated_empty_help_no_leading_space references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None-True-(DEPRECATED)]) |
| 13 | `tests/test_options.py::test_do_not_show_default_empty_multiple` | 1 | test_do_not_show_default_empty_multiple references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 14 | `tests/test_options.py::test_do_not_show_no_default` | 1 | test_do_not_show_no_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 15 | `tests/test_options.py::test_dynamic_default_help_special_method` | 1 | test_dynamic_default_help_special_method references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 16 | `tests/test_options.py::test_file_type_help_default` | 1 | test_file_type_help_default references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method |
| 17 | `tests/test_options.py::test_hide_false_default_boolean_flag_value[False]` | 1 | test_hide_false_default_boolean_flag_value references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [False]) |
| 18 | `tests/test_options.py::test_hide_false_default_boolean_flag_value[None]` | 1 | test_hide_false_default_boolean_flag_value references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [None]) |
| 19 | `tests/test_options.py::test_intrange_default_help_text[type0-1<=x<=32]` | 1 | test_intrange_default_help_text references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [type0-1<=x<=32]) |
| 20 | `tests/test_options.py::test_intrange_default_help_text[type1-1<x<32]` | 1 | test_intrange_default_help_text references `click.Command`, which resolves to `click.core.Command`; references the class that owns a changed method (parametrized variant [type1-1<x<32]) |

## 0004-echo-styles (`echo-styles`)

- changed symbols: `click.termui`: ``, `style`
- candidates evaluated: 60; selected: 20
- baseline runs: 2; cache baseline hit: False
- fail-to-pass overlap: none
- consistency problems: []
- excluded before execution (unrepresentable ids): 218

| # | node id | tier | reason |
| ---: | --- | ---: | --- |
| 1 | `tests/test_utils/test_echo.py::test_echo_color_flag` | 0 | test_echo_color_flag references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 2 | `tests/test_termui.py::test_prompt_and_confirm_ansi_respects_color[confirm-no-color]` | 0 | test_prompt_and_confirm_ansi_respects_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [confirm-no-color]) |
| 3 | `tests/test_termui.py::test_prompt_and_confirm_ansi_respects_color[confirm-color]` | 0 | test_prompt_and_confirm_ansi_respects_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [confirm-color]) |
| 4 | `tests/test_termui.py::test_prompt_and_confirm_ansi_respects_color[prompt-no-color]` | 0 | test_prompt_and_confirm_ansi_respects_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [prompt-no-color]) |
| 5 | `tests/test_termui.py::test_get_pager_file_nullpager_keeps_stringio_stream` | 0 | test_get_pager_file_nullpager_keeps_stringio_stream references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 6 | `tests/test_utils/test_style.py::test_styling[styles0--]` | 0 | test_styling references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [styles0--]) |
| 7 | `tests/test_utils/test_style.py::test_styling[styles0--38;5;91m]` | 0 | test_styling references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [styles0--38;5;91m]) |
| 8 | `tests/test_utils/test_style.py::test_styling[styles0--x\ny]` | 0 | test_styling references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [styles0--x\ny]) |
| 9 | `tests/test_utils/test_style.py::test_unstyle_exception_message` | 0 | test_unstyle_exception_message references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 10 | `tests/test_utils/test_style.py::test_styling_invalid_color[-fg]` | 0 | test_styling_invalid_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [-fg]) |
| 11 | `tests/test_utils/test_style.py::test_styling_invalid_color[-bg]` | 0 | test_styling_invalid_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [-bg]) |
| 12 | `tests/test_utils/test_style.py::test_styling_invalid_color[banana-fg]` | 0 | test_styling_invalid_color references `click.style`, which resolves to `click.termui.style`; references a changed definition (parametrized variant [banana-fg]) |
| 13 | `tests/test_custom_classes.py::test_context_formatter_class` | 0 | test_context_formatter_class references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 14 | `tests/test_testing.py::test_with_color` | 0 | test_with_color references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 15 | `tests/test_testing.py::test_with_color_errors` | 0 | test_with_color_errors references `click.style`, which resolves to `click.termui.style`; references a changed definition |
| 16 | `tests/test_basic.py::test_cast_multi_default[2-False-None-None]` | 2 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references a definition that calls or constructs the changed one (parametrized variant [2-False-None-None]) |
| 17 | `tests/test_basic.py::test_cast_multi_default[2-False-default1-expect1]` | 2 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references a definition that calls or constructs the changed one (parametrized variant [2-False-default1-expect1]) |
| 18 | `tests/test_basic.py::test_cast_multi_default[None-True-None-expect2]` | 2 | test_cast_multi_default references `click.Command`, which resolves to `click.core.Command`; references a definition that calls or constructs the changed one (parametrized variant [None-True-None-expect2]) |
| 19 | `tests/test_basic.py::test_help_invalid_default` | 2 | test_help_invalid_default references `click.Command`, which resolves to `click.core.Command`; references a definition that calls or constructs the changed one |
| 20 | `tests/test_basic.py::test_param_named_help[no-collision]` | 2 | test_param_named_help references `click.Command`, which resolves to `click.core.Command`; references a definition that calls or constructs the changed one (parametrized variant [no-collision]) |

## Overlap summary

| task | F2P | P2P | overlap |
| --- | ---: | ---: | --- |
| 0001-prog-placeholder | 24 | 20 | none |
| 0002-command-aliases | 54 | 20 | none |
| 0003-option-constraints | 48 | 20 | none |
| 0004-echo-styles | 9 | 20 | none |

Every selected pass-to-pass id passes twice at the pristine baseline and once with gold, and no pass-to-pass id appears in any fail-to-pass manifest.

