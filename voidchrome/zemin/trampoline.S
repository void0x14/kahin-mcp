/* Minimal runtime ABI bindings for zemin freestanding C++ objects. */
  .text
  .section .zemin.text, "ax", @progbits

  .globl memcpy
  .hidden memcpy
  .type memcpy, @function
memcpy:
  jmp *__zemin_got_memcpy(%rip)

  .globl memmove
  .hidden memmove
  .type memmove, @function
memmove:
  jmp *__zemin_got_memmove(%rip)

  .globl memset
  .hidden memset
  .type memset, @function
memset:
  jmp *__zemin_got_memset(%rip)

  .globl memcmp
  .hidden memcmp
  .type memcmp, @function
memcmp:
  jmp *__zemin_got_memcmp(%rip)

  .globl strlen
  .hidden strlen
  .type strlen, @function
strlen:
  jmp *__zemin_got_strlen(%rip)

  .globl snprintf
  .hidden snprintf
  .type snprintf, @function
snprintf:
  jmp *__zemin_gotplt_snprintf(%rip)

  .globl vsnprintf
  .hidden vsnprintf
  .type vsnprintf, @function
vsnprintf:
  jmp *__zemin_gotplt_vsnprintf(%rip)

  .globl _Znwm
  .hidden _Znwm
  .type _Znwm, @function
_Znwm:
  jmp __zemin_va_op_new

  .globl _Znam
  .hidden _Znam
  .type _Znam, @function
_Znam:
  jmp __zemin_va_op_new_arr

  .globl _ZdlPv
  .hidden _ZdlPv
  .type _ZdlPv, @function
_ZdlPv:
  jmp __zemin_va_op_del

  .globl _ZdlPvm
  .hidden _ZdlPvm
  .type _ZdlPvm, @function
_ZdlPvm:
  jmp __zemin_va_op_del_sized

  .globl _ZdaPv
  .hidden _ZdaPv
  .type _ZdaPv, @function
_ZdaPv:
  jmp __zemin_va_op_del

  .globl _ZdaPvm
  .hidden _ZdaPvm
  .type _ZdaPvm, @function
_ZdaPvm:
  jmp __zemin_va_op_del_sized

  .globl __cxa_pure_virtual
  .hidden __cxa_pure_virtual
  .type __cxa_pure_virtual, @function
__cxa_pure_virtual:
  ud2

  .globl __cxa_atexit
  .hidden __cxa_atexit
  .type __cxa_atexit, @function
__cxa_atexit:
  xorl %eax, %eax
  ret

  .globl __zemin_dt_init_tail
  .hidden __zemin_dt_init_tail
  .type __zemin_dt_init_tail, @function
__zemin_dt_init_tail:
  call __zemin_runtime_init
  addq $8, %rsp
  ret

  .section .note.GNU-stack, "", @progbits
