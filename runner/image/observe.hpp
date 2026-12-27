// This header is only injected into the opt-in interactive diagnostic build.
// Add explicit stops inside #ifdef CODEBENCH_OBSERVE in training code if needed.
#pragma once
#ifdef CODEBENCH_OBSERVE
extern "C" void __cb_explicit_stop(const char*, int, const char*);
#define CB_BREAK() __cb_explicit_stop(__FILE__, __LINE__, __func__)
#endif
