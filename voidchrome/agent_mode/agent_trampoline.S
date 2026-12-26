/* VoidChrome native --agent mode ABI wrappers (AGENTM01). */
  .text
  .section .agent.text, "ax", @progbits

  .globl memcpy
  .hidden memcpy
  .type memcpy, @function
memcpy:
  jmp *__agent_got_memcpy(%rip)

  .globl memmove
  .hidden memmove
  .type memmove, @function
memmove:
  jmp *__agent_got_memmove(%rip)

  .globl memset
  .hidden memset
  .type memset, @function
memset:
  jmp *__agent_got_memset(%rip)

  .globl memcmp
  .hidden memcmp
  .type memcmp, @function
memcmp:
  jmp *__agent_got_memcmp(%rip)

  .globl strlen
  .hidden strlen
  .type strlen, @function
strlen:
  jmp *__agent_got_strlen(%rip)

  .globl snprintf
  .hidden snprintf
  .type snprintf, @function
snprintf:
  jmp *__agent_gotplt_snprintf(%rip)

  .globl __agent_hook_get_default_user_data_dir
  .hidden __agent_hook_get_default_user_data_dir
  .type __agent_hook_get_default_user_data_dir, @function
__agent_hook_get_default_user_data_dir:
  jmp agent_get_default_user_data_dir

  .globl __agent_hook_check_real_profile
  .hidden __agent_hook_check_real_profile
  .type __agent_hook_check_real_profile, @function
__agent_hook_check_real_profile:
  jmp agent_check_real_profile

  .globl __agent_hook_select_port
  .hidden __agent_hook_select_port
  .type __agent_hook_select_port, @function
__agent_hook_select_port:
  jmp agent_select_port

  .globl __agent_hook_file_url_to_path
  .hidden __agent_hook_file_url_to_path
  .type __agent_hook_file_url_to_path, @function
__agent_hook_file_url_to_path:
  jmp agent_file_url_to_path

  /* Chains in front of WHOUSE02 on DevToolsHttpHandler::OnJsonRequest (0x533a0d0) */
  .globl __agent_hook_on_json_request
  .hidden __agent_hook_on_json_request
  .type __agent_hook_on_json_request, @function
__agent_hook_on_json_request:
  push %rdi
  push %rsi
  push %rdx
  call agent_on_json_request
  test %eax, %eax
  pop %rdx
  pop %rsi
  pop %rdi
  jnz 1f
  jmp __agent_orig_on_json_request
1:
  ret

  /* ProfileManager::CreateMultiProfileAsync (0x0a120290) */
  .globl __agent_hook_create_multi_profile
  .hidden __agent_hook_create_multi_profile
  .type __agent_hook_create_multi_profile, @function
__agent_hook_create_multi_profile:
  push %rdi
  push %rsi
  push %rdx
  push %rcx
  push %r8
  mov %rcx, %rdi
  mov %r8, %rsi
  call agent_block_create_profile
  test %eax, %eax
  pop %r8
  pop %rcx
  pop %rdx
  pop %rsi
  pop %rdi
  jnz 1f
  jmp __agent_orig_create_multi_profile
1:
  ret

  /* DeleteProfileAtPath (0x0f483b70) */
  .globl __agent_hook_delete_profile
  .hidden __agent_hook_delete_profile
  .type __agent_hook_delete_profile, @function
__agent_hook_delete_profile:
  push %rdi
  push %rsi
  sub $8, %rsp
  call agent_is_active
  add $8, %rsp
  pop %rsi
  pop %rdi
  test %eax, %eax
  jnz 1f
  jmp __agent_orig_delete_profile
1:
  ret

  /* ProfileAttributesEntry::SetLocalName (0x0a1254c0) */
  .globl __agent_hook_set_local_name
  .hidden __agent_hook_set_local_name
  .type __agent_hook_set_local_name, @function
__agent_hook_set_local_name:
  push %rdi
  push %rsi
  push %rdx
  call agent_is_active
  test %eax, %eax
  pop %rdx
  pop %rsi
  pop %rdi
  jnz 1f
  jmp __agent_orig_set_local_name
1:
  ret

  /* ProfileAttributesEntry::SetAvatarIconIndex (0x0a125ca0) */
  .globl __agent_hook_set_avatar_icon
  .hidden __agent_hook_set_avatar_icon
  .type __agent_hook_set_avatar_icon, @function
__agent_hook_set_avatar_icon:
  push %rdi
  push %rsi
  sub $8, %rsp
  call agent_is_active
  add $8, %rsp
  pop %rsi
  pop %rdi
  test %eax, %eax
  jnz 1f
  jmp __agent_orig_set_avatar_icon
1:
  ret

  /* ProfilePicker::Show (0x0f474bd0) */
  .globl __agent_hook_picker_show
  .hidden __agent_hook_picker_show
  .type __agent_hook_picker_show, @function
__agent_hook_picker_show:
  push %rdi
  call agent_is_active
  pop %rdi
  test %eax, %eax
  jnz 1f
  jmp __agent_orig_picker_show
1:
  ret

  /* ProfilePicker::SwitchToProfile (0x0f475230) */
  .globl __agent_hook_picker_switch
  .hidden __agent_hook_picker_switch
  .type __agent_hook_picker_switch, @function
__agent_hook_picker_switch:
  push %rdi
  push %rsi
  push %rdx
  mov %rdx, %rsi
  call agent_filter_switch_profile
  test %eax, %eax
  pop %rdx
  pop %rsi
  pop %rdi
  jnz 1f
  jmp __agent_orig_picker_switch
1:
  ret

  .section .agent.data, "aw", @progbits
  .align 8
  .globl __agent_got_memcpy
  .hidden __agent_got_memcpy
__agent_got_memcpy:
  .quad 0

  .globl __agent_got_memmove
  .hidden __agent_got_memmove
__agent_got_memmove:
  .quad 0

  .globl __agent_got_memset
  .hidden __agent_got_memset
__agent_got_memset:
  .quad 0

  .globl __agent_got_memcmp
  .hidden __agent_got_memcmp
__agent_got_memcmp:
  .quad 0

  .globl __agent_got_strlen
  .hidden __agent_got_strlen
__agent_got_strlen:
  .quad 0

  .globl __agent_gotplt_snprintf
  .hidden __agent_gotplt_snprintf
__agent_gotplt_snprintf:
  .quad 0
