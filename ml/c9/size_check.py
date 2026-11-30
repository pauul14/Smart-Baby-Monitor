"""V5 size check with the DSP shim (deviation: see port/arm_dsp_shim.h). verify.py and c9_net.c stay as declared."""
import sys

sys.dont_write_bytecode = True
import verify  # noqa: E402

verify.ARM_FLAGS += ["-include", str(verify.PORT / "arm_dsp_shim.h")]
sys.exit(verify.size())
