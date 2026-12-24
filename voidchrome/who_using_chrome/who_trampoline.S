/* VoidChrome WhoUsingChromePenceresi freestanding ABI bağlayıcıları (zemin bağımsız). */
  .text
  .section .who.text, "ax", @progbits

  .globl memcpy
  .hidden memcpy
  .type memcpy, @function
memcpy:
  jmp *__who_got_memcpy(%rip)

  .globl memmove
  .hidden memmove
  .type memmove, @function
memmove:
  jmp *__who_got_memmove(%rip)

  .globl memset
  .hidden memset
  .type memset, @function
memset:
  jmp *__who_got_memset(%rip)

  .globl memcmp
  .hidden memcmp
  .type memcmp, @function
memcmp:
  jmp *__who_got_memcmp(%rip)

  .globl strlen
  .hidden strlen
  .type strlen, @function
strlen:
  jmp *__who_got_strlen(%rip)

  .globl snprintf
  .hidden snprintf
  .type snprintf, @function
snprintf:
  jmp *__who_gotplt_snprintf(%rip)

  .globl __cxa_pure_virtual
  .hidden __cxa_pure_virtual
  .type __cxa_pure_virtual, @function
__cxa_pure_virtual:
  ud2

  /* DevToolsHttpHandler::OnJsonRequest (0x533a0d0) giriş kancası.
   * who_on_json_request(rdi, esi, rdx) 1 dönerse yanıt gönderilmiştir;
   * 0 dönerse orijinal 13 baytlık prolog adasına atlanır. */
  .globl __who_hook_on_json_request
  .hidden __who_hook_on_json_request
  .type __who_hook_on_json_request, @function
__who_hook_on_json_request:
  push %rdi
  push %rsi
  push %rdx
  call who_on_json_request
  test %eax, %eax
  pop %rdx
  pop %rsi
  pop %rdi
  jnz 1f
  jmp __who_orig_on_json_request
1:
  ret

  /* BuildSigninURL (0xf48e5a0) giriş kancası: mode=create_account için
   * doğrudan https://accounts.google.com/signup GURL döndürür (g_want_signup=1). */
  .globl __who_hook_build_signin_url
  .hidden __who_hook_build_signin_url
  .type __who_hook_build_signin_url, @function
__who_hook_build_signin_url:
  push %rdi
  push %rsi
  sub $8, %rsp
  call who_build_signin_url
  add $8, %rsp
  pop %rsi
  pop %rdi
  test %eax, %eax
  jnz 1f
  jmp __who_orig_build_signin_url
1:
  mov %rdi, %rax
  ret

  .section .who.data, "aw", @progbits
  .align 8
  .globl __who_got_memcpy
  .hidden __who_got_memcpy
__who_got_memcpy:
  .quad 0

  .globl __who_got_memmove
  .hidden __who_got_memmove
__who_got_memmove:
  .quad 0

  .globl __who_got_memset
  .hidden __who_got_memset
__who_got_memset:
  .quad 0

  .globl __who_got_memcmp
  .hidden __who_got_memcmp
__who_got_memcmp:
  .quad 0

  .globl __who_got_strlen
  .hidden __who_got_strlen
__who_got_strlen:
  .quad 0

  .globl __who_gotplt_snprintf
  .hidden __who_gotplt_snprintf
__who_gotplt_snprintf:
  .quad 0
