#!/usr/bin/env python3
"""
Quantum + Post-Quantum (BB84 + PQC) Hybrid Simulator — Ultimate Single-File Demo

Improvements:
 - Bob visible in both quantum and classical channels
 - Optional real PQC via oqs (if installed), fallback simulated PQC signature
 - Simple error-correction (demo Cascade-like parity correction)
 - Privacy amplification (SHA-256) to derive final secure key
 - Clean UI, fixed display issues, robust session save/load, PDF export (optional)
Author: ChatGPT (GPT-5 Thinking mini) — Enhanced "ultimate" version
"""
# print("<<<<< RUNNING LATEST VERSION CHECK >>>>>") # Keep for now if needed

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import scrolledtext
import threading, time, random, hashlib, math, os, json, datetime, io, sys
from collections import deque
from functools import partial

# plotting
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt

# Optional PQC: try to use oqs if available (real PQC). Otherwise simulated.
USE_OQS = False
try:
    # Check if oqs is importable
    __import__('oqs')
    import oqs # Now actually import it
    # Check if any signature mechanisms are enabled
    # *** CORRECTED HERE (Using oqs.Signature.get_enabled_sigs) ***
    if oqs.Signature.get_enabled_sigs():
        USE_OQS = True
        print("OQS library found and signature mechanisms are enabled.")
    else:
        # print("OQS library found, but no signature mechanisms seem to be enabled.") # Message removed
        pass
except ImportError:
    # print("OQS library not found. Using simulated PQC.") # Message removed
    USE_OQS = False
except Exception as e:
    # print(f"An error occurred during OQS check: {e}. Using simulated PQC.") # Message removed
    USE_OQS = False


# Optional PDF export
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as pdfcanvas
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

# Sound helpers (optional)
if sys.platform.startswith("win"):
    try:
        import winsound
        def play_sound_beep():
            # Play asynchronously to avoid blocking
            winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        def play_sound_beep(): pass
elif sys.platform.startswith("darwin"):
    def play_sound_beep():
        # Run in background to avoid blocking
        os.system("afplay /System/Library/Sounds/Ping.aiff &")
else:
    # Linux/other - check for common sound players
    def _linux_beep():
        # Use a simple print as a fallback if sound players aren't found or cause issues
        # This avoids reliance on specific paths or commands.
        print("\a", end='', flush=True) # Try sending the ASCII BEL character
        pass
    try:
        play_sound_beep = _linux_beep # Default to BEL character
        # Example check (adjust paths if needed for your system)
        # if os.path.exists("/usr/bin/paplay"):
        #     def play_paplay(): os.system("paplay /usr/share/sounds/freedesktop/stereo/dialog-information.oga &")
        #     play_sound_beep = play_paplay
        # elif os.path.exists("/usr/bin/aplay"):
        #     def play_aplay(): os.system("aplay /usr/share/sounds/alsa/Front_Center.wav &") # Example sound
        #     play_sound_beep = play_aplay
    except Exception:
        def play_sound_beep(): pass # Fallback if setup fails


# ---------------------------
# Default config
# ---------------------------
DEFAULT_KEY_LENGTH = 256
DEFAULT_QBER_THRESHOLD = 0.11
DEFAULT_EFF_THRESHOLD = 0.25
DEFAULT_FIBER_LOSS = 0.02
DEFAULT_EVE_CORRUPTION = 0.20
DEFAULT_PQC_LATENCY = 0.45
DEFAULT_SPEED = 1.0

# ---------------------------
# Utility functions
# ---------------------------
def now_ts():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def sha256_short(s, length=48):
    # Ensure input is bytes before hashing
    if isinstance(s, str):
        s_bytes = s.encode('utf-8')
    elif isinstance(s, bytes):
        s_bytes = s
    else:
        s_bytes = str(s).encode('utf-8') # Fallback for other types
    return hashlib.sha256(s_bytes).hexdigest()[:length]

def shannon_entropy(bitstring):
    """Compute Shannon entropy in bits per symbol (0..1 for binary string)."""
    n = len(bitstring)
    if n == 0:
        return 0.0
    p0 = bitstring.count('0') / n
    p1 = 1.0 - p0 # Faster than counting '1's
    h = 0.0
    if p0 > 0:
        h -= p0 * math.log2(p0)
    if p1 > 0:
        h -= p1 * math.log2(p1)
    return h

def bits_to_hex_str(bstr):
    if not bstr:
        return ""
    try:
        # Pad with leading zeros if length is not a multiple of 4
        remainder = len(bstr) % 4
        if remainder != 0:
            bstr = '0' * (4 - remainder) + bstr

        i = int(bstr, 2)
        # Calculate required hex length (1 hex char per 4 bits)
        hex_len = (len(bstr) + 3) // 4
        h = hex(i)[2:].zfill(hex_len) # Pad hex string if needed
        return h
    except ValueError: # Handle case where bstr might contain non '0' or '1'
        print(f"Warning: Invalid characters in bitstring for hex conversion: {bstr[:20]}...")
        # Attempt partial conversion or return error indicator
        valid_bstr = "".join(c for c in bstr if c in '01')
        if not valid_bstr: return "??INVALID??"
        # Retry with cleaned string (padding might be off now)
        try:
            i = int(valid_bstr, 2)
            hex_len = (len(valid_bstr) + 3) // 4
            return hex(i)[2:].zfill(hex_len) + "?PARTIAL?"
        except:
            return "??CONV_ERROR??"


# ---------------------------
# Simple demo error-correction (Cascade-like) and privacy amplification
# ---------------------------
def parity(bits_iterable):
    """Calculates parity (0 or 1) of an iterable of bits (0s/1s or '0'/'1's)."""
    p = 0
    for bit in bits_iterable:
        try:
            # Handle both integer 0/1 and string '0'/'1'
            if int(bit) == 1:
                p ^= 1 # XOR with 1 flips the parity bit
        except (ValueError, TypeError):
            pass # Ignore non-bit values
    return p

def cascade_error_correction(alice_bits, bob_bits, max_passes=4):
    """
    Simplified Cascade-like error correction demo. Modifies bob_bits in place.
    Returns: (list of corrected alice_bits, list of corrected bob_bits, list of log messages)
    """
    a = list(alice_bits) # Ensure lists
    b = list(bob_bits)
    n = len(a)
    if n == 0 or len(b) != n:
        return a, b, ["Error: Input lists empty or mismatched length."]

    log = []
    # Convert inputs to list of ints if they are strings
    try:
        a = [int(bit) for bit in a]
        b = [int(bit) for bit in b]
    except (ValueError, TypeError):
        return alice_bits, bob_bits, ["Error: Input lists contain non-bit values."]

    total_corrections = 0

    # We shuffle indices for each pass to randomize block boundaries
    indices = list(range(n))

    for p in range(1, max_passes + 1):
        random.shuffle(indices) # Shuffle indices for this pass

        # Block size calculation: Start large, decrease. Ensure minimum size 2.
        block_size = max(2, n // (2**p))

        log.append(f" Cascade Pass {p}: Block Size ≈ {block_size}, comparing shuffled blocks")
        corrected_in_pass = 0

        num_blocks = (n + block_size - 1) // block_size # Calculate number of blocks needed

        for k in range(num_blocks):
            # Define block using shuffled indices
            start_idx = k * block_size
            end_idx = min(n, (k + 1) * block_size)
            block_indices = indices[start_idx:end_idx]

            if len(block_indices) < 1: continue # Skip empty blocks

            # Get bits for the current block using the shuffled indices
            alice_block_bits = [a[idx] for idx in block_indices]
            bob_block_bits = [b[idx] for idx in block_indices]

            # Compare parity
            if parity(alice_block_bits) != parity(bob_block_bits):
                log.append(f"  Mismatch in block {k+1} (indices ~{block_indices[0]}..{block_indices[-1]}) - searching...")

                # Binary search within this block *indices* to find ONE error
                low, high = 0, len(block_indices)
                error_relative_idx = -1

                while high - low > 1:
                    mid = (low + high) // 2
                    # Compare parity of the first half of the current sub-block indices
                    sub_indices = block_indices[low:mid]
                    if not sub_indices: low = mid; continue # Error in second half if first is empty
                    sub_alice = [a[idx] for idx in sub_indices]
                    sub_bob = [b[idx] for idx in sub_indices]
                    if parity(sub_alice) != parity(sub_bob): high = mid
                    else: low = mid

                error_relative_idx = low

                if 0 <= error_relative_idx < len(block_indices):
                    actual_error_index = block_indices[error_relative_idx]
                    if 0 <= actual_error_index < n:
                        log.append(f"  Potential error found at original index {actual_error_index}. Correcting Bob's bit.")
                        b[actual_error_index] = 1 - b[actual_error_index] # Flip Bob's bit
                        corrected_in_pass += 1
                        total_corrections += 1
                    else:
                        log.append(f"  Error: Invalid index {actual_error_index} derived during search.")
                else:
                    log.append(f"  Binary search failed to isolate error in block {k+1}.")

        log.append(f"  Pass {p} completed. {corrected_in_pass} corrections made.")

    log.append(f"Cascade finished. Total corrections: {total_corrections}.")
    return a, b, log


def privacy_amplification(bitstring, out_len=128):
    """
    Privacy amplification: compress a raw key (string of '0'/'1') to fixed-length final key.
    Uses SHA-256 hashing. Note: This is a simplified approach, real PA uses universal hash functions.
    """
    if not bitstring:
        return "".zfill(out_len) # Return zeros if no input

    out_len = max(16, min(out_len, 256)) # Ensure reasonable output length

    try:
        digest = hashlib.sha256(bitstring.encode('utf-8')).hexdigest()
        full_hash_bin = bin(int(digest, 16))[2:].zfill(256)

        amplified_key = full_hash_bin
        current_hash_hex = digest

        while len(amplified_key) < out_len:
            current_hash_hex = hashlib.sha256(current_hash_hex.encode('utf-8')).hexdigest()
            amplified_key += bin(int(current_hash_hex, 16))[2:].zfill(256)

        return amplified_key[:out_len]

    except Exception as e:
        print(f"Error during privacy amplification: {e}")
        return "".zfill(out_len) # Return zeros on error

# ---------------------------
# PQC helpers (real if oqs is installed)
# ---------------------------
class PQCSigner:
    def __init__(self):
        self.use_oqs = False
        self.sig = None
        self.priv = None
        self.pub = None
        self.sig_alg_name = "SIMULATED-HMAC-SHA256" # Default name

        if USE_OQS:
            try:
                # *** CORRECTED HERE (Using oqs.Signature.get_enabled_sigs) ***
                # Get the list of enabled signature algorithms
                available_sigs = oqs.Signature.get_enabled_sigs()
                sig_choice = None
                priority = ['Dilithium2', 'Dilithium3', 'Dilithium5']

                for alg in priority:
                    if alg in available_sigs: sig_choice = alg; break
                if not sig_choice and available_sigs: sig_choice = available_sigs[0]

                if sig_choice:
                    self.sig = oqs.Signature(sig_choice)
                    print(f"Attempting to generate keypair for {sig_choice}...")
                    self.pub, self.priv = self.sig.generate_keypair()
                    self.use_oqs = True
                    self.sig_alg_name = sig_choice
                    print(f"Successfully initialized OQS with {self.sig_alg_name}.")
                else:
                    # print("OQS is available, but no suitable/enabled signature algorithms found.") # Message removed
                    self.use_oqs = False
            except oqs.MechanismNotEnabledError as e:
                # print(f"OQS Error: The selected mechanism '{sig_choice}' is not enabled in your liboqs build. {e}") # Message removed
                self.use_oqs = False
            except Exception as e:
                # print(f"Failed to initialize OQS signature mechanism: {e}") # Message removed
                # import traceback; traceback.print_exc()
                self.use_oqs = False
        else:
            # print("OQS not used. Using simulation.") # Message removed
            pass


    def sign(self, message: bytes) -> bytes:
        if self.use_oqs and self.sig and self.priv:
            try: return self.sig.sign(message, self.priv)
            except Exception as e: print(f"OQS sign error: {e}. Falling back.")

        sim_key = b"a_fixed_insecure_key_for_demonstration"
        sim_sig = hashlib.sha256(sim_key + message).digest()
        return b"SIM:" + sim_sig[:16]


    def verify(self, message: bytes, signature: bytes) -> bool:
        if self.use_oqs and self.sig and self.pub:
            try: return self.sig.verify(message, signature, self.pub)
            except Exception: return False # Treat any OQS verify exception as failure

        elif signature.startswith(b"SIM:"):
            sim_key = b"a_fixed_insecure_key_for_demonstration"
            expected_digest = hashlib.sha256(sim_key + message).digest()
            expected_sig_part = expected_digest[:16]
            return signature[4:] == expected_sig_part
        else:
            print("Verification failed: Sig format unknown.")
            return False

# ---------------------------
# Main app
# ---------------------------
class QuantumPQCApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Quantum + PQC Hybrid Simulator — Ultimate Demo")
        self.geometry("1400x860")
        self.minsize(1200,760)
        self.configure(bg="#071018")
        self.protocol("WM_DELETE_WINDOW", self.safe_close)

        # State flags
        self.running = False
        self._stop_requested = False

        # Variables (UI)
        self.message_var = tk.StringVar(value="Confidential IEEE Research Data")
        self.key_length = tk.IntVar(value=DEFAULT_KEY_LENGTH)
        self.qber_threshold = tk.DoubleVar(value=DEFAULT_QBER_THRESHOLD)
        self.eff_threshold = tk.DoubleVar(value=DEFAULT_EFF_THRESHOLD)
        self.fiber_loss = tk.DoubleVar(value=DEFAULT_FIBER_LOSS)
        self.eve_corruption = tk.DoubleVar(value=DEFAULT_EVE_CORRUPTION)
        self.pqc_latency = tk.DoubleVar(value=DEFAULT_PQC_LATENCY)
        self.speed = tk.DoubleVar(value=DEFAULT_SPEED)
        self.seed_var = tk.StringVar(value="")
        self.sim_eve = tk.BooleanVar(value=False)
        self.sim_mitm = tk.BooleanVar(value=False)
        self.auto_repeat = tk.BooleanVar(value=False)
        self.auto_runs = tk.IntVar(value=1)
        self.fullscreen = tk.BooleanVar(value=False)
        self.sounds = tk.BooleanVar(value=False)

        # Protocol data
        self.alice_bits = []; self.alice_bases = []
        self.bob_bases = []; self.bob_measured = []
        self.sifted_alice = []; self.sifted_bob = []
        self.raw_key_bin = ""; self.key_bin = ""; self.key_hex = ""
        self.final_key = "" # after privacy amplification
        self.qber = 0.0; self.efficiency = 0.0; self.entropy_bits_per_symbol = 0.0

        # History for charts
        self.history_qber = deque(maxlen=400); self.history_eff = deque(maxlen=400)
        self.history_idx = deque(maxlen=400); self.run_id = 0

        # Animation objects
        self.photon_objs = []; self.packet_objs = []

        # PQC signer (optional real)
        self.pqc = PQCSigner()

        # Build UI
        self._build_ui()
        self._init_plots()
        self.after_idle(self._draw_static_canvases) # Initial draw after setup
        self._tutorial_overlay_shown = False

        # Initialize logs
        self._set(self.q_log, "Quantum channel idle...\n")
        self._set(self.c_log, "Classical channel idle...\n")

    # ---------------------------
    # UI building
    # ---------------------------
    def _build_ui(self):
        # Header Frame
        header = tk.Frame(self, bg="#051018", height=72)
        header.pack(side=tk.TOP, fill=tk.X, padx=0, pady=0) # No padding for header
        header.pack_propagate(False)
        tk.Label(header, text="⚛️  Simulation and Analysis of a QKD-PQC Protocol for Secure Communication Channel Authentication ", bg="#051018",
                 fg="#6be3ff", font=("Arial", 20, "bold")).pack(pady=(6,0))
        tk.Label(header, text="BB84 QKD + CRYSTALS-Dilithium-style PQC | Visual Demo & Metrics",
                 bg="#051018", fg="#9fb6c6", font=("Arial", 10)).pack()

        # Controls Frame
        ctrl = tk.Frame(self, bg="#08121a")
        ctrl.pack(side=tk.TOP, fill=tk.X, padx=10, pady=8)
        # Configure columns for better spacing if needed
        ctrl.columnconfigure(0, weight=1); ctrl.columnconfigure(1, weight=0); ctrl.columnconfigure(2, weight=1)

        # Left Controls (Message)
        left_ctrl = tk.Frame(ctrl, bg="#08121a")
        left_ctrl.grid(row=0, column=0, sticky='w', padx=(4,15))
        tk.Label(left_ctrl, text="Plaintext Message:", bg="#08121a", fg="#e6f6ff").pack(anchor='w')
        tk.Entry(left_ctrl, textvariable=self.message_var, width=56, bg="#0b1520", fg="#cbeffd", insertbackground="#cbeffd").pack(anchor='w')

        # Middle Controls (Checkboxes)
        mid_ctrl = tk.Frame(ctrl, bg="#08121a")
        mid_ctrl.grid(row=0, column=1, sticky='w', padx=15)
        tk.Checkbutton(mid_ctrl, text="Intercept-Resend (Eve)", variable=self.sim_eve, bg="#08121a", fg="#ffb3b3", selectcolor="#222").grid(row=0, column=0, sticky="w")
        tk.Checkbutton(mid_ctrl, text="MITM (classical)", variable=self.sim_mitm, bg="#08121a", fg="#ffdca3", selectcolor="#222").grid(row=0, column=1, sticky="w", padx=12)
        tk.Checkbutton(mid_ctrl, text="Play Sounds (optional)", variable=self.sounds, bg="#08121a", fg="#9fb6c6", selectcolor="#222").grid(row=1, column=0, pady=(6,0), sticky="w", columnspan=2)

        # Right Controls (Buttons)
        right_ctrl = tk.Frame(ctrl, bg="#08121a")
        right_ctrl.grid(row=0, column=2, sticky='e', padx=(15,4))
        self.run_btn = tk.Button(right_ctrl, text="▶ RUN PROTOCOL", bg="#1f7a1f", fg="white", font=("Arial", 11, "bold"), command=self.start_button, width=16, height=2, bd=0, relief=tk.FLAT)
        self.run_btn.grid(row=0, column=0, padx=6)
        tk.Button(right_ctrl, text="⟲ RESET", command=self.reset_all, bg="#2f2f2f", fg="#ddd", width=10, height=2).grid(row=0, column=1, padx=6)
        tk.Button(right_ctrl, text="EXPORT", command=self.export_report, bg="#2f2f2f", fg="#ddd", width=10, height=2).grid(row=0, column=2, padx=6) # Shortened text
        tk.Button(right_ctrl, text="HELP", command=self.show_tutorial, bg="#2f2f2f", fg="#ddd", width=8, height=2).grid(row=0, column=3, padx=6)


        # Main content area Frame
        main = tk.Frame(self, bg="#071018")
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0,10))
        main.columnconfigure(0, weight=3, minsize=400) # Give left more weight
        main.columnconfigure(1, weight=2, minsize=300) # Right column
        main.rowconfigure(0, weight=1) # Allow rows to expand

        # Left Column Frame
        left = tk.Frame(main, bg="#081218")
        left.grid(row=0, column=0, sticky="nsew", padx=(0,6))
        # Configure rows inside left column
        left.rowconfigure(0, weight=1); left.rowconfigure(1, weight=1); left.rowconfigure(2, weight=1)
        left.columnconfigure(0, weight=1) # <-- **FIX**


        # Right Column Frame
        right = tk.Frame(main, bg="#081218")
        right.grid(row=0, column=1, sticky="nsew", padx=(6,0))
        # Configure rows/weights for right column content
        right.rowconfigure(0, weight=1) # Classical channel panel
        right.rowconfigure(1, weight=0) # Metrics (fixed height)
        right.rowconfigure(2, weight=2) # Plot area (expand)
        right.rowconfigure(3, weight=0) # Toolbar (fixed height)
        right.columnconfigure(0, weight=1) # <-- **FIX**

        # --- Populate Left Column ---
        # Alice Panel
        alice_panel = self._panel(left, "ALICE — State Prep & PQC Signature", "#0e1b24")
        alice_panel.grid(row=0, column=0, sticky="nsew", padx=6, pady=6) # <-- **FIX**
        self.alice_matrix = scrolledtext.ScrolledText(alice_panel, height=7, bg="#001814", fg="#8affd1", font=("Courier", 10), state=tk.DISABLED, wrap=tk.NONE)
        self.alice_matrix.pack(fill=tk.BOTH, expand=True, padx=6, pady=(6,0)) # Expand text within panel
        self.alice_pqc_label = tk.Label(alice_panel, text="PQC: Awaiting...", bg="#0e1b24", fg="#9fb6c6", anchor="w", justify=tk.LEFT)
        self.alice_pqc_label.pack(fill=tk.X, padx=6, pady=(2,6))

        # Quantum Channel Panel
        q_panel = self._panel(left, "QUANTUM CHANNEL — Single-Photon Fiber", "#120e25")
        q_panel.grid(row=1, column=0, sticky="nsew", padx=6, pady=6) # <-- **FIX**
        self.q_canvas = tk.Canvas(q_panel, height=170, bg="#000000", highlightthickness=2, highlightbackground="#8957e5")
        self.q_canvas.pack(fill=tk.X, padx=8, pady=(8,2)) # Fill X only
        self.q_sub_label = tk.Label(q_panel, text="Alice → Photon stream → Bob", bg="#120e25", fg="#cfe8ff", font=("Arial", 8))
        self.q_sub_label.pack(fill=tk.X, padx=8, pady=(0,4))
        self.q_log = scrolledtext.ScrolledText(q_panel, height=6, bg="#0a0015", fg="#b98cff", font=("Consolas", 9), state=tk.DISABLED, wrap=tk.WORD) # Smaller font
        self.q_log.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0,6)) # Expand log


        # Bob Panel
        bob_panel = self._panel(left, "BOB — Measurement & Verification", "#1b1207")
        bob_panel.grid(row=2, column=0, sticky="nsew", padx=6, pady=6) # <-- **FIX**
        self.bob_matrix = scrolledtext.ScrolledText(bob_panel, height=7, bg="#001a1a", fg="#8feff8", font=("Courier", 10), state=tk.DISABLED, wrap=tk.NONE)
        self.bob_matrix.pack(fill=tk.BOTH, expand=True, padx=6, pady=(6,0))
        self.bob_pqc_label = tk.Label(bob_panel, text="PQC: Awaiting...", bg="#1b1207", fg="#9fb6c6", anchor="w", justify=tk.LEFT)
        self.bob_pqc_label.pack(fill=tk.X, padx=6, pady=(2,6))


        # --- Populate Right Column ---
        # Classical Channel Panel
        c_panel = self._panel(right, "CLASSICAL CHANNEL — PQC Authenticated", "#071018")
        c_panel.grid(row=0, column=0, sticky="nsew", padx=6, pady=6) # <-- **FIX**
        self.c_canvas = tk.Canvas(c_panel, height=170, bg="#000000", highlightthickness=2, highlightbackground="#58a6ff")
        self.c_canvas.pack(fill=tk.X, padx=8, pady=(8,2))
        self.c_sub_label = tk.Label(c_panel, text="Alice → Signed Messages → Bob", bg="#071018", fg="#cfe8ff", font=("Arial", 8))
        self.c_sub_label.pack(fill=tk.X, padx=8, pady=(0,4))
        self.c_log = scrolledtext.ScrolledText(c_panel, height=8, bg="#001018", fg="#8fe3ff", font=("Consolas", 9), state=tk.DISABLED, wrap=tk.WORD) # Smaller font
        self.c_log.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0,6))

        # Metrics Frame (Fixed Height)
        metrics = tk.Frame(right, bg="#071018")
        metrics.grid(row=1, column=0, sticky="ew", padx=6, pady=(4,6)) # <-- **FIX**
        self.status_label = tk.Label(metrics, text="IDLE", bg="#071018", fg="#9fb6c6", font=("Arial", 11, "bold"))
        self.status_label.pack(side=tk.LEFT, padx=(6,10))
        self.qber_label = tk.Label(metrics, text="QBER: 0.00%", bg="#071018", fg="#8fe3ff", font=("Arial", 9))
        self.qber_label.pack(side=tk.LEFT, padx=10)
        self.eff_label = tk.Label(metrics, text="Efficiency: 0.0%", bg="#071018", fg="#b98cff", font=("Arial", 9))
        self.eff_label.pack(side=tk.LEFT, padx=10)
        self.entropy_label = tk.Label(metrics, text="Entropy: 0.0", bg="#071018", fg="#9fb6c6", font=("Arial", 9)) # Shorter label
        self.entropy_label.pack(side=tk.LEFT, padx=10)


        # Plot Area Frame (Expands)
        plot_area = tk.Frame(right, bg="#071018")
        plot_area.grid(row=2, column=0, sticky="nsew", padx=6, pady=6) # <-- **FIX**
        self.plot_container = plot_area # Assign the frame itself

        # Toolbar Frame (Fixed Height)
        toolbar = tk.Frame(right, bg="#071018")
        toolbar.grid(row=3, column=0, sticky="ew", padx=6, pady=(0,6)) # <-- **FIX**
        # Reduce padding and font size for toolbar buttons
        btn_font = ("Arial", 8); btn_padx=4; btn_pady=2
        tk.Button(toolbar, text="COPY BIN", command=self.copy_key_bin, bg="#2f5f2f", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)
        tk.Button(toolbar, text="COPY HEX", command=self.copy_key_hex, bg="#2f5f2f", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)
        tk.Button(toolbar, text="SAVE KEY", command=self.save_key, bg="#2f5f2f", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)
        tk.Button(toolbar, text="SAVE SES", command=self.save_session, bg="#444", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)
        tk.Button(toolbar, text="LOAD SES", command=self.load_session, bg="#444", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)
        tk.Button(toolbar, text="CLR LOGS", command=self.clear_logs, bg="#444", fg="#fff", font=btn_font, padx=btn_padx, pady=btn_pady).pack(side=tk.LEFT, padx=3)


        # Bottom Controls Frame
        bottom = tk.Frame(self, bg="#071018")
        bottom.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0,10))
        # Use grid for better alignment in bottom bar
        bottom.columnconfigure(0, weight=0); bottom.columnconfigure(1, weight=1) # Label, Scale
        bottom.columnconfigure(2, weight=0); bottom.columnconfigure(3, weight=1)
        bottom.columnconfigure(4, weight=0); bottom.columnconfigure(5, weight=1)
        bottom.columnconfigure(6, weight=0); bottom.columnconfigure(7, weight=0); bottom.columnconfigure(8, weight=0)
        bottom.columnconfigure(9, weight=2) # Spacer
        bottom.columnconfigure(10, weight=0)

        tk.Label(bottom, text="KeyLen", bg="#071018", fg="#cfeef7", font=("Arial", 9)).grid(row=0, column=0, padx=(6,0), sticky='w')
        ttk.Scale(bottom, from_=8, to=2048, orient=tk.HORIZONTAL, variable=self.key_length, length=180).grid(row=0, column=1, padx=(2,6), sticky='ew')

        tk.Label(bottom, text="Speed", bg="#071018", fg="#cfeef7", font=("Arial", 9)).grid(row=0, column=2, padx=(10,0), sticky='w')
        ttk.Scale(bottom, from_=0.1, to=5.0, orient=tk.HORIZONTAL, variable=self.speed, length=120).grid(row=0, column=3, padx=(2,6), sticky='ew')

        tk.Label(bottom, text="EveRate", bg="#071018", fg="#cfeef7", font=("Arial", 9)).grid(row=0, column=4, padx=(10,0), sticky='w')
        ttk.Scale(bottom, from_=0.01, to=0.5, orient=tk.HORIZONTAL, variable=self.eve_corruption, length=130).grid(row=0, column=5, padx=(2,6), sticky='ew')

        tk.Checkbutton(bottom, text="AUTO", variable=self.auto_repeat, bg="#071018", fg="#9fb6c6", font=("Arial", 9), selectcolor="#222").grid(row=0, column=6, padx=8)
        tk.Label(bottom, text="Runs", bg="#071018", fg="#9fb6c6", font=("Arial", 9)).grid(row=0, column=7, padx=(8,0))
        tk.Spinbox(bottom, from_=1, to=100, width=4, textvariable=self.auto_runs).grid(row=0, column=8, padx=(2,4))

        # Spacer frame
        # tk.Frame(bottom, bg="#071018").grid(row=0, column=9, sticky='ew')

        tk.Checkbutton(bottom, text="FULLSCREEN", variable=self.fullscreen, command=self.toggle_fullscreen, bg="#071018", fg="#9fb6c6", font=("Arial", 9), selectcolor="#222").grid(row=0, column=10, padx=8, sticky='e')


        # Progress Bars Frame (Place above bottom controls)
        self.progress_frame = tk.Frame(self, bg="#071018")
        self.progress_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0,6))
        tk.Label(self.progress_frame, text="QBER / Thr:", bg="#071018", fg="#cfeef7").pack(side=tk.LEFT, padx=(6,2))
        self.qber_pb = ttk.Progressbar(self.progress_frame, orient=tk.HORIZONTAL, length=200, mode='determinate', maximum=100)
        self.qber_pb.pack(side=tk.LEFT, padx=4)
        tk.Label(self.progress_frame, text="Effic / Thr:", bg="#071018", fg="#cfeef7").pack(side=tk.LEFT, padx=(10,2))
        self.eff_pb = ttk.Progressbar(self.progress_frame, orient=tk.HORIZONTAL, length=200, mode='determinate', maximum=100)
        self.eff_pb.pack(side=tk.LEFT, padx=4)


    # --- CORRECTED _panel method ---
    def _panel(self, parent, title, bg):
        """Creates a LabelFrame panel within the parent."""
        f = tk.LabelFrame(parent, text=title, bg=bg, fg="#dbeff9", bd=1, font=("Arial",10,"bold"))
        # Pack the panel within its parent (left or right frame).
        # Set expand=False as the parent grid cell manages expansion.
        # f.pack(fill=tk.BOTH, expand=False, padx=6, pady=6) # <<< **REMOVED THIS LINE - IT WAS THE BUG**
        return f
    # --- END CORRECTED _panel method ---

    def toggle_fullscreen(self):
        # Toggle fullscreen state
        new_state = not self.attributes("-fullscreen")
        self.attributes("-fullscreen", new_state)
        # Update checkbox variable accordingly
        self.fullscreen.set(new_state)


    # --- [ _init_plots, _update_plots methods remain the same ] ---
    def _init_plots(self):
        self.fig, (self.ax_q, self.ax_e) = plt.subplots(2,1, figsize=(6,4), dpi=110, facecolor='#071018') # Set fig background
        plt.subplots_adjust(left=0.15, right=0.95, top=0.9, bottom=0.1, hspace=0.4) # Adjust layout

        # Style axes
        for ax in [self.ax_q, self.ax_e]:
            ax.set_facecolor('#0d1117')
            ax.spines['top'].set_color('none')
            ax.spines['right'].set_color('none')
            ax.spines['bottom'].set_color('#555555')
            ax.spines['left'].set_color('#555555')
            ax.tick_params(axis='x', colors='#9fb6c6')
            ax.tick_params(axis='y', colors='#9fb6c6')
            ax.yaxis.label.set_color('#9fb6c6')
            ax.xaxis.label.set_color('#9fb6c6')
            ax.title.set_color('#dbeff9')

        self.ax_q.set_title("QBER per Run")
        self.ax_q.set_ylabel("QBER")
        self.ax_q.set_ylim(0, 0.6) # Initial reasonable limit
        self.ax_q.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
        # Add threshold line for QBER
        self.qber_thresh_line = self.ax_q.axhline(DEFAULT_QBER_THRESHOLD, color='#f85149', linestyle='--', linewidth=1, label=f'Threshold ({DEFAULT_QBER_THRESHOLD*100:.0f}%)')
        # Use legend that updates
        self.q_legend = self.ax_q.legend(handles=[self.qber_thresh_line], fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7)


        self.ax_e.set_title("Sifting Efficiency per Run")
        self.ax_e.set_ylabel("Efficiency") # Remove (%) for consistency
        self.ax_e.set_xlabel("Run Index")
        self.ax_e.set_ylim(0, 1.05) # Efficiency is 0-1
        self.ax_e.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
        # Add threshold line for Efficiency
        self.eff_thresh_line = self.ax_e.axhline(DEFAULT_EFF_THRESHOLD, color='#ffcc00', linestyle='--', linewidth=1, label=f'Threshold ({DEFAULT_EFF_THRESHOLD*100:.0f}%)')
        # Use legend that updates
        self.e_legend = self.ax_e.legend(handles=[self.eff_thresh_line], fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7)


        # Embed plot in Tkinter
        self.canvas_plot = FigureCanvasTkAgg(self.fig, master=self.plot_container)
        self.canvas_widget = self.canvas_plot.get_tk_widget()
        self.canvas_widget.configure(bg='#071018') # Match background
        self.canvas_widget.pack(fill=tk.BOTH, expand=True)

    def _update_plots(self):
        # Get current threshold values
        q_thresh = self.qber_threshold.get()
        e_thresh = self.eff_threshold.get()

        if not self.history_idx: # No data to plot
            # Clear plots if no history
            self.ax_q.clear()
            self.ax_e.clear()
            # Re-apply styling and threshold lines after clear
            self.ax_q.set_title("QBER per Run", color='#dbeff9'); self.ax_q.set_ylabel("QBER", color='#9fb6c6')
            self.ax_q.set_ylim(0, 0.6); self.ax_q.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
            self.qber_thresh_line = self.ax_q.axhline(q_thresh, color='#f85149', linestyle='--', linewidth=1, label=f'Threshold ({q_thresh*100:.0f}%)')
            self.q_legend = self.ax_q.legend(handles=[self.qber_thresh_line], fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7)


            self.ax_e.set_title("Sifting Efficiency per Run", color='#dbeff9'); self.ax_e.set_ylabel("Efficiency", color='#9fb6c6')
            self.ax_e.set_xlabel("Run Index", color='#9fb6c6'); self.ax_e.set_ylim(0, 1.05)
            self.ax_e.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
            self.eff_thresh_line = self.ax_e.axhline(e_thresh, color='#ffcc00', linestyle='--', linewidth=1, label=f'Threshold ({e_thresh*100:.0f}%)')
            self.e_legend = self.ax_e.legend(handles=[self.eff_thresh_line], fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7)


            # Re-style axes ticks after clear
            for ax in [self.ax_q, self.ax_e]:
                ax.tick_params(axis='x', colors='#9fb6c6')
                ax.tick_params(axis='y', colors='#9fb6c6')

            try: # Add try-except for drawing
                self.canvas_plot.draw_idle()
            except Exception as e:
                print(f"Error drawing empty plot: {e}")
            return

        # Convert deque to lists for plotting
        x_data = list(self.history_idx)
        qber_data = list(self.history_qber)
        eff_data = list(self.history_eff)

        # Update QBER plot
        self.ax_q.clear() # Clear previous data lines and threshold
        self.ax_q.plot(x_data, qber_data, marker='.', linestyle='-', linewidth=1, color='#8fe3ff', label='QBER')
        # Dynamically adjust Y limit, ensure threshold is visible
        max_qber = max(qber_data + [q_thresh, 0.1]) # Include threshold and a minimum value
        self.ax_q.set_ylim(0, max_qber * 1.25) # Increase multiplier slightly
        # Re-add threshold line with current value
        self.qber_thresh_line = self.ax_q.axhline(q_thresh, color='#f85149', linestyle='--', linewidth=1, label=f'Threshold ({q_thresh*100:.0f}%)')
        self.ax_q.set_title("QBER per Run", color='#dbeff9')
        self.ax_q.set_ylabel("QBER", color='#9fb6c6')
        self.ax_q.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
        self.q_legend = self.ax_q.legend(fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7) # Update legend


        # Update Efficiency plot
        self.ax_e.clear() # Clear previous data lines and threshold
        self.ax_e.plot(x_data, eff_data, marker='.', linestyle='-', linewidth=1, color='#b98cff', label='Efficiency')
        self.ax_e.set_ylim(0, 1.05) # Efficiency is 0-1
        # Re-add threshold line with current value
        self.eff_thresh_line = self.ax_e.axhline(e_thresh, color='#ffcc00', linestyle='--', linewidth=1, label=f'Threshold ({e_thresh*100:.0f}%)')
        self.ax_e.set_title("Sifting Efficiency per Run", color='#dbeff9')
        self.ax_e.set_ylabel("Efficiency", color='#9fb6c6')
        self.ax_e.set_xlabel("Run Index", color='#9fb6c6')
        self.ax_e.grid(True, alpha=0.15, color='#aaaaaa', linestyle=':')
        self.e_legend = self.ax_e.legend(fontsize='small', labelcolor='#9fb6c6', facecolor='#161b22', framealpha=0.7) # Update legend


        # Re-style axes ticks after clear
        for ax in [self.ax_q, self.ax_e]:
            ax.tick_params(axis='x', colors='#9fb6c6')
            ax.tick_params(axis='y', colors='#9fb6c6')

        # Redraw the canvas
        try:
            self.canvas_plot.draw_idle()
        except Exception as e:
            print(f"Error updating plot: {e}")

    # --- [ _draw_static_canvases method remains the same robust version ] ---
    def _draw_static_canvases(self):
        # Nested functions to draw each canvas
        def draw_q():
            try:
                # Check if canvas exists before proceeding
                if not hasattr(self, 'q_canvas') or not self.q_canvas or not self.q_canvas.winfo_exists():
                    # print("Quantum canvas not ready or destroyed.")
                    return # Exit if canvas doesn't exist

                self.q_canvas.delete("all")
                w = self.q_canvas.winfo_width()

                # If width is still minimal, schedule a retry and exit
                if w <= 10:
                    # print(f"Quantum canvas width too small ({w}), retrying draw...")
                    self.after(100, draw_q) # Retry after 100ms
                    return

                h = self.q_canvas.winfo_height() # Use actual height
                if h <= 10: h = 170 # Fallback height if needed

                # Draw quantum wave
                pts=[]
                amplitude = h * 0.15
                mid_y = h * 0.5
                wavelength_factor = w * 0.1
                for x in range(0, w + 10, 5): # Ensure wave covers canvas edge
                    y = mid_y + amplitude * math.sin(x / max(1, wavelength_factor)) # Avoid div by zero
                    pts.extend([x,y])
                if len(pts) >= 4:
                    self.q_canvas.create_line(pts, fill="#8957e5", width=3, smooth=True, tags="wave")

                # Node positions and size
                node_radius = min(30, h * 0.2) # Scale radius slightly with height
                node_y = mid_y
                alice_x, bob_x = 50, w - 50

                # Alice node
                self.q_canvas.create_oval(alice_x - node_radius, node_y - node_radius, alice_x + node_radius, node_y + node_radius,
                                          fill="#1f6feb", outline="#58a6ff", width=3, tags="alice_node")
                self.q_canvas.create_text(alice_x, node_y - node_radius*0.3, text="ALICE", fill="white", font=("Arial", 10, "bold"), tags="alice_node")
                self.q_canvas.create_text(alice_x, node_y + node_radius*0.4, text="Source", fill="#cfe8ff", font=("Arial", 8), tags="alice_node")

                # Bob node
                self.q_canvas.create_oval(bob_x - node_radius, node_y - node_radius, bob_x + node_radius, node_y + node_radius,
                                          fill="#9e6a03", outline="#ffa657", width=3, tags="bob_node")
                self.q_canvas.create_text(bob_x, node_y - node_radius*0.3, text="BOB", fill="white", font=("Arial", 10, "bold"), tags="bob_node")
                self.q_canvas.create_text(bob_x, node_y + node_radius*0.4, text="Detector", fill="#ffdca3", font=("Arial", 8), tags="bob_node")

                # Status LED (top right) - ensure it's within bounds
                led_r = 12
                led_x = max(led_r + 5, w - 40) # Position from right edge
                led_y = led_r + 13 # Position from top edge
                # Create LED or update if it exists
                if hasattr(self, 'q_led') and self.q_led is not None and self.q_led in self.q_canvas.find_all():
                    self.q_canvas.coords(self.q_led, led_x - led_r, led_y - led_r, led_x + led_r, led_y + led_r)
                else:
                    self.q_led = self.q_canvas.create_oval(led_x - led_r, led_y - led_r, led_x + led_r, led_y + led_r,
                                                           fill="#30363d", outline="white", width=2, tags="q_led")

                self.q_canvas.create_text(led_x, led_y + led_r + 8, text="Q-STATUS", fill="#8b949e", font=("Arial", 7, "bold"), tags="q_led_text") # Added tag

                # Bottom label
                self.q_canvas.create_text(w/2, h - 16, text="Quantum Channel: Single Photons", fill="#9fb6c6", font=("Arial", 9), tags="q_label")

            except tk.TclError as e:
                pass # print(f"TclError drawing quantum canvas: {e}")
            except Exception as e:
                print(f"Unexpected error drawing quantum canvas: {e}")
                import traceback; traceback.print_exc()

        def draw_c():
            try:
                # Check if canvas exists before proceeding
                if not hasattr(self, 'c_canvas') or not self.c_canvas or not self.c_canvas.winfo_exists():
                    # print("Classical canvas not ready or destroyed.")
                    return # Exit if canvas doesn't exist

                self.c_canvas.delete("all")
                w = self.c_canvas.winfo_width()

                # If width is still minimal, schedule a retry and exit
                if w <= 10:
                    # print(f"Classical canvas width too small ({w}), retrying draw...")
                    self.after(100, draw_c) # Retry after 100ms
                    return

                h = self.c_canvas.winfo_height() # Use actual height
                if h <= 10: h = 170 # Fallback height if needed

                # Channel lines
                line_y_offset = max(4, h * 0.05) # Scale offset slightly
                line_start_x, line_end_x = 60, w - 60
                mid_y = h * 0.5
                self.c_canvas.create_line(line_start_x, mid_y - line_y_offset, line_end_x, mid_y - line_y_offset,
                                          fill="#58a6ff", width=6, tags="c_line")
                self.c_canvas.create_line(line_start_x, mid_y + line_y_offset, line_end_x, mid_y + line_y_offset,
                                          fill="#58a6ff", width=6, tags="c_line")


                # Node positions and size
                node_width, node_height = min(60, w * 0.1), min(50, h * 0.3) # Scale node size
                node_y = mid_y
                alice_x, bob_x = 50, w - 50 # X positions near edges

                # Alice node (rectangle)
                self.c_canvas.create_rectangle(alice_x - node_width//2, node_y - node_height//2, alice_x + node_width//2, node_y + node_height//2,
                                               fill="#1f6feb", outline="#58a6ff", width=3, tags="alice_node")
                self.c_canvas.create_text(alice_x, node_y, text="ALICE", fill="white", font=("Arial", 10, "bold"), tags="alice_node")

                # Bob node (rectangle)
                self.c_canvas.create_rectangle(bob_x - node_width//2, node_y - node_height//2, bob_x + node_width//2, node_y + node_height//2,
                                               fill="#9e6a03", outline="#ffa657", width=3, tags="bob_node")
                self.c_canvas.create_text(bob_x, node_y, text="BOB", fill="white", font=("Arial", 10, "bold"), tags="bob_node")

                # Status LED (top right) - ensure it's within bounds
                led_r = 12
                led_x = max(led_r + 5, w - 40) # Position from right edge
                led_y = led_r + 13 # Position from top edge
                # Create or update LED
                if hasattr(self, 'c_led') and self.c_led is not None and self.c_led in self.c_canvas.find_all():
                    self.c_canvas.coords(self.c_led, led_x - led_r, led_y - led_r, led_x + led_r, led_y + led_r)
                else:
                    self.c_led = self.c_canvas.create_oval(led_x - led_r, led_y - led_r, led_x + led_r, led_y + led_r,
                                                           fill="#30363d", outline="white", width=2, tags="c_led")

                # Draw text relative to LED position
                self.c_canvas.create_text(led_x, led_y + led_r + 8, text="C-STATUS", fill="#8b949e", font=("Arial", 7, "bold"), tags="c_status_text")


                # Bottom label
                self.c_canvas.create_text(w/2, h - 16, text="Classical Channel (PQC Authenticated)", fill="#9fb6c6", font=("Arial", 9), tags="c_label")

            except tk.TclError as e:
                pass # print(f"TclError drawing classical canvas: {e}")
            except Exception as e:
                print(f"Unexpected error drawing classical canvas: {e}")
                import traceback; traceback.print_exc()

        # Use after_idle to schedule the drawing after the main window's event loop
        # has processed pending events, making it more likely that sizes are correct.
        self.after_idle(draw_q)
        self.after_idle(draw_c)


    # ---------------------------
    # Runner logic (threaded)
    # ---------------------------
    # ... [ _start_button, _run_multiple, _run_once methods ... ] ...
    def start_button(self):
        if self.running:
            messagebox.showinfo("Running", "Simulation already running.")
            return
        # Redraw canvases before starting, in case window was resized
        self._draw_static_canvases()
        runs = int(self.auto_runs.get()) if self.auto_repeat.get() else 1
        threading.Thread(target=self._run_multiple, args=(runs,), daemon=True).start()

    def _run_multiple(self, runs=1):
        self._stop_requested = False
        for i in range(runs):
            if self._stop_requested:
                break
            self.run_id += 1
            self._run_once(self.run_id)
            if self.auto_repeat.get() and i < runs-1 and not self._stop_requested:
                pause_duration = max(0.1, 0.8 / float(self.speed.get())) # Ensure minimum pause
                time.sleep(pause_duration)

        # Ensure UI updates happen on main thread after loop finishes or stops
        def finalize_ui():
            if not self._stop_requested: # Only set to IDLE if not stopped
                self._label(self.status_label, "IDLE", "#9fb6c6")
            self.run_btn.config(state=tk.NORMAL, text="▶ RUN PROTOCOL", bg="#1f7a1f")
        self.after(0, finalize_ui)


    def _run_once(self, run_idx=1):
        try:
            self.running = True
            # Update button state via main thread
            def update_btn_running():
                self.run_btn.config(state=tk.DISABLED, text="⏳ Running...", bg="#6e7681")
            self.after(0, update_btn_running)

            self._label(self.status_label, "QKD INIT", "#bc8cff")
            if self.sounds.get():
                play_sound_beep()
            speed = float(self.speed.get())
            if speed <= 0: speed = 0.1 # Prevent division by zero or negative sleep

            # optional seed
            seed = self.seed_var.get().strip()
            if seed:
                try: s = int(seed)
                except Exception: s = sum(ord(c) for c in seed)
                random.seed(s + int(time.time())) # Add time to make seed vary
            else:
                random.seed() # Use system time/entropy

            KEY_LENGTH = int(self.key_length.get())
            if KEY_LENGTH <= 0: KEY_LENGTH = 1 # Prevent issues
            is_eve = bool(self.sim_eve.get())
            is_mitm = bool(self.sim_mitm.get())
            eve_corrupt = float(self.eve_corruption.get())
            fiber_loss = float(self.fiber_loss.get())
            pqc_latency = float(self.pqc_latency.get())
            msg_str = self.message_var.get() or "Hello QKD"
            msg_bytes = msg_str.encode('utf-8') # Use bytes for crypto

            # reset small states for this run
            self.qber = 0.0; self.efficiency = 0.0
            self.key_bin = ""; self.key_hex = ""; self.final_key = ""

            self._append(self.q_log, f"\n[{now_ts()}] RUN {run_idx} START (KEY_LEN={KEY_LENGTH})\n")
            self._append(self.c_log, f"\n[{now_ts()}] CLASSICAL SESSION START\n")
            self._label(self.alice_pqc_label, "PQC: Generating signature...", "#9fb6c6")
            self._label(self.bob_pqc_label, "PQC: Awaiting signature...", "#9fb6c6")

            # Alice prepares bits and bases
            self.alice_bits = [random.randint(0,1) for _ in range(KEY_LENGTH)]
            self.alice_bases = [random.choice(['Z','X']) for _ in range(KEY_LENGTH)]
            self._display_matrix(self.alice_matrix, self.alice_bits, self.alice_bases)
            self._animate_photons(show_eve=is_eve)
            self._set_canvas_led(self.q_canvas, self.q_led, "#56d364" if not is_eve else "#f85149")
            self._append(self.q_log, f"  Alice prepared {KEY_LENGTH} qubits (Z:{self.alice_bases.count('Z')} X:{self.alice_bases.count('X')})\n")
            time.sleep(max(0.01, 0.45 / speed))

            # Transmission + Bob measure
            error_rate = fiber_loss
            if is_eve:
                error_rate = eve_corrupt # Override
                self._append(self.q_log, f"  ⚠️ EVE active: introducing ~{error_rate*100:.1f}% errors\n")
            else:
                self._append(self.q_log, f"  Clean channel (base error rate {fiber_loss*100:.2f}%)\n")

            self.bob_bases = [random.choice(['Z','X']) for _ in range(KEY_LENGTH)]
            self.bob_measured = []
            for i in range(KEY_LENGTH):
                bit = self.alice_bits[i]
                if self.alice_bases[i] != self.bob_bases[i]: bit = random.randint(0,1)
                if random.random() < error_rate: bit ^= 1
                self.bob_measured.append(bit)

            self._display_matrix(self.bob_matrix, self.alice_bits, self.bob_bases, self.bob_measured)
            matches = sum(1 for i in range(KEY_LENGTH) if self.alice_bases[i] == self.bob_bases[i])
            self._append(self.q_log, f"  Bob measured {KEY_LENGTH} qubits, basis agreement on {matches}/{KEY_LENGTH} (~{matches/KEY_LENGTH*100:.1f}%)\n")
            time.sleep(max(0.01, 0.35 / speed))

            # PQC sign
            self._label(self.status_label, "PQC AUTH", "#ffa657")
            self._append(self.c_log, f"  Alice: Generating PQC signature ({self.pqc.sig_alg_name})...\n")
            session_info = f"RUN{run_idx}|{now_ts()}|KLEN{KEY_LENGTH}|MSG_HASH{sha256_short(msg_str,12)}".encode('utf-8')
            try: sig = self.pqc.sign(session_info)
            except Exception as e:
                self._append(self.c_log, f"  🚨 ERROR during PQC signing: {e}\n"); self._label(self.status_label, "PQC SIGN ERROR", "#f85149"); return

            time.sleep(max(0.01, pqc_latency / speed))
            sig_display = sig.hex()[:24] if isinstance(sig, bytes) else str(sig)[:24] # Display hex
            self._label(self.alice_pqc_label, f"Signature ({self.pqc.sig_alg_name}): {sig_display}...", "#56d364")
            self._append(self.c_log, f"  Signature sent (hash: {sha256_short(sig, 18)})\n") # Hash the actual signature bytes
            self._animate_packet("PQC-SIG")
            time.sleep(max(0.01, 0.45 / speed))

            # MITM simulation OR Bob verifies
            verified_ok = False
            if is_mitm:
                self._append(self.c_log, "  🚨 MITM attempt: Tampering signature/message!\n")
                self._animate_packet("MITM-TAMPER")
                time.sleep(max(0.01, 0.45 / speed))
                # Simulate Bob verifying original signature against TAMPERED data
                tampered_session_info = session_info + b"_tampered"
                try: verified_ok = self.pqc.verify(tampered_session_info, sig)
                except Exception as e: self._append(self.c_log, f"  🚨 MITM verify error: {e}\n"); verified_ok = False

                if not verified_ok:
                    self._append(self.c_log, "  Bob: Verification FAILED! PQC detected tampering/MITM.\n")
                    self._label(self.bob_pqc_label, "VERIFY: FAILED — MITM DETECTED", "#f85149"); self._label(self.status_label, "MITM DETECTED", "#f85149"); return
                else: # Should not happen with correct PQC
                    self._append(self.c_log, "  ⚠️ MITM verification PASSED unexpectedly!\n"); self._label(self.bob_pqc_label, "VERIFY: PASSED (MITM MISSED!)", "#ffcc00"); self._label(self.status_label, "MITM MISSED", "#ffcc00"); return
            else:
                # Bob verifies authentic signature
                try: verified_ok = self.pqc.verify(session_info, sig)
                except Exception as e: self._append(self.c_log, f"  🚨 PQC verify error: {e}\n"); verified_ok = False

                if not verified_ok:
                    self._append(self.c_log, "  Bob: Verification FAILED — Invalid signature.\n"); self._label(self.bob_pqc_label, "VERIFY: FAILED - Invalid Sig", "#f85149"); self._label(self.status_label, "AUTH FAILED", "#f85149"); return
                else:
                    self._append(self.c_log, "  Bob: Verification PASSED. Classical channel authenticated.\n"); self._label(self.bob_pqc_label, f"VERIFY: PASSED ({self.pqc.sig_alg_name})", "#56d364"); self._set_canvas_led(self.c_canvas, self.c_led, "#56d364"); time.sleep(max(0.01, 0.25 / speed))

            # --- Proceed only if PQC passed ---

            # SIFTING
            self._label(self.status_label, "SIFTING", "#ffa657")
            self.sifted_alice = []; self.sifted_bob = []
            if len(self.alice_bases) == len(self.bob_bases):
                for i in range(KEY_LENGTH):
                    if self.alice_bases[i] == self.bob_bases[i]:
                        if i < len(self.alice_bits) and i < len(self.bob_measured):
                            self.sifted_alice.append(self.alice_bits[i])
                            self.sifted_bob.append(self.bob_measured[i])
            else: self._append(self.c_log, "  🚨 Error: Bases length mismatch.\n"); return

            sifted_len = len(self.sifted_alice)
            self.efficiency = (sifted_len / KEY_LENGTH) if KEY_LENGTH > 0 else 0.0
            self._append(self.c_log, f"  Sifting complete: {sifted_len} bits retained (Efficiency: {self.efficiency*100:.1f}%)\n")
            time.sleep(max(0.01, 0.15 / speed))

            # QBER Calculation
            self._label(self.status_label, "QBER ANALYSIS", "#ffa657")
            errors = 0; self.qber = 0.0
            if sifted_len > 0:
                errors = sum(1 for i in range(sifted_len) if self.sifted_alice[i] != self.sifted_bob[i])
                self.qber = errors / sifted_len
            else: self._append(self.q_log, "  No bits sifted, QBER is 0.\n")

            self._append(self.q_log, f"  QBER computed on sifted key: {errors}/{sifted_len} errors = {self.qber*100:.2f}%\n")
            q_thresh = self.qber_threshold.get(); e_thresh = self.eff_threshold.get()
            qcol = "#56d364" if self.qber <= q_thresh else "#f85149"
            ecol = "#56d364" if self.efficiency >= e_thresh else "#f85149"
            self._label(self.qber_label, f"QBER: {self.qber*100:.2f}%", qcol)
            self._label(self.eff_label, f"Efficiency: {self.efficiency*100:.1f}%", ecol)

            # Update progress bars relative to thresholds
            qber_progress = min(100, (self.qber / max(0.001, q_thresh)) * 100)
            eff_progress = min(100, (self.efficiency / max(0.001, e_thresh)) * 100) if e_thresh > 0 else (100 if self.efficiency > 0 else 0)
            self.qber_pb['value'] = qber_progress
            self.eff_pb['value'] = eff_progress
            self.update_idletasks()

            # Abort conditions
            if self.qber > q_thresh:
                self._append(self.q_log, f"  🚨 QBER > Threshold. ABORTING.\n"); self._label(self.status_label, "EVE DETECTED", "#f85149"); self._set_canvas_led(self.q_canvas, self.q_led, "#f85149"); play_sound_beep(); self.history_qber.append(self.qber); self.history_eff.append(self.efficiency); self.history_idx.append(run_idx); self._update_plots(); return
            if self.efficiency < e_thresh:
                self._append(self.q_log, f"  🚨 Efficiency < Threshold. ABORTING.\n"); self._label(self.status_label, "LOW EFFICIENCY", "#f85149"); play_sound_beep(); self.history_qber.append(self.qber); self.history_eff.append(self.efficiency); self.history_idx.append(run_idx); self._update_plots(); return

            # ERROR CORRECTION
            self._label(self.status_label, "ERROR CORRECTION", "#ffa657")
            key_material_bits = []
            if sifted_len > 0:
                a_sifted = self.sifted_alice[:]; b_sifted = self.sifted_bob[:]
                corrected_a, corrected_b, ec_log = cascade_error_correction(a_sifted, b_sifted, max_passes=4)
                for L in ec_log: self._append(self.c_log, L) # Append handles newline
                errors_after_ec = sum(1 for i in range(sifted_len) if corrected_a[i] != corrected_b[i])
                self._append(self.c_log, f"  Error correction finished. Remaining errors: {errors_after_ec}/{sifted_len}")
                key_material_bits = corrected_b # Use Bob's corrected bits
            else: self._append(self.c_log, "  Skipping error correction: No sifted bits.")
            time.sleep(max(0.01, 0.25 / speed))

            # PRIVACY AMPLIFICATION
            self._label(self.status_label, "PRIVACY AMP", "#ffa657")
            if key_material_bits:
                raw_key_bin_str = "".join(map(str, key_material_bits))
                target_len = min(256, max(16, sifted_len // 2)) # e.g., half length, cap 16-256
                self.final_key = privacy_amplification(raw_key_bin_str, out_len=target_len)
                self.key_bin = self.final_key
                self.key_hex = bits_to_hex_str(self.key_bin)
                self._append(self.q_log, f"  Privacy amplification: Derived final key ({len(self.final_key)} bits)")
                if self.key_bin:
                    key_sha_final = hashlib.sha256(self.key_bin.encode()).hexdigest()
                    self._append(self.q_log, f"  Final Key SHA-256: {key_sha_final[:48]}...")
            else: self._append(self.q_log, "  Skipping privacy amplification: No key material.")
            time.sleep(max(0.01, 0.25 / speed))

            # Update Entropy
            entropy_final = shannon_entropy(self.key_bin)
            self.entropy_bits_per_symbol = entropy_final
            self._label(self.entropy_label, f"Entropy: {entropy_final:.4f}", "#9fb6c6") # Shorter label

            # OTP Demo
            self._label(self.status_label, "DATA EXCHANGE", "#56d364")
            if not self.key_bin:
                self._append(self.c_log, "  🚨 Cannot encrypt/decrypt: No final key."); self._label(self.status_label, "KEY GEN FAILED", "#f85149")
            else:
                try:
                    msg_bin = "".join(format(ord(c), "08b") for c in msg_str)
                    key_to_use = self.key_bin
                    if len(key_to_use) < len(msg_bin):
                        self._append(self.c_log, "  ⚠️ Final key shorter than msg! Padding (INSECURE DEMO).")
                        random_padding = ''.join(random.choice('01') for _ in range(len(msg_bin) - len(key_to_use)))
                        key_to_use += random_padding
                    key_slice = key_to_use[:len(msg_bin)]

                    # XOR and convert to hex
                    ciphertext_bin = ''.join(str(int(m) ^ int(k)) for m, k in zip(msg_bin, key_slice))
                    ciphertext_hex = bits_to_hex_str(ciphertext_bin)
                    self._append(self.c_log, f"  OTP Ciphertext (hex): {ciphertext_hex[:80]}{'...' if len(ciphertext_hex)>80 else ''}")
                    self._animate_packet("OTP DATA")
                    time.sleep(max(0.01, 0.35 / speed))

                    # Bob decrypts
                    decrypted_bits = ''.join(str(int(c) ^ int(k)) for c, k in zip(ciphertext_bin, key_slice))
                    recovered_msg = ""
                    for i in range(0, len(decrypted_bits) - len(decrypted_bits) % 8, 8):
                        chunk = decrypted_bits[i:i+8]
                        try: recovered_msg += chr(int(chunk, 2))
                        except ValueError: recovered_msg += '?' # Handle non-ASCII bytes
                        except Exception as char_e: print(f"Char conversion err: {char_e}"); recovered_msg += '?'

                    self._append(self.c_log, f"  Bob decrypted message: \"{recovered_msg}\"")
                    verify = "PASSED" if recovered_msg == msg_str else "FAILED"
                    self._append(self.c_log, f"  Message Verification: {verify}")
                    final_status_color = "#56d364" if verify=="PASSED" else "#f85149"
                    final_status_text = "SUCCESS" if verify=="PASSED" else "DECRYPT FAIL"
                    self._label(self.status_label, final_status_text, final_status_color)

                except Exception as e:
                    self._append(self.c_log, f"  🚨 Error during OTP: {e}")
                    import traceback; print(traceback.format_exc())
                    self._label(self.status_label, "OTP ERROR", "#f85149")

            self._append(self.q_log, f"[{now_ts()}] RUN {run_idx} COMPLETE — QBER {self.qber*100:.2f}% | EFF {self.efficiency*100:.1f}% | Final Key Len {len(self.key_bin)}")

            # Update history and plot
            self.history_qber.append(self.qber); self.history_eff.append(self.efficiency); self.history_idx.append(run_idx)
            self._update_plots()
            if self.sounds.get(): play_sound_beep()

        except Exception as e:
            # Log unexpected errors
            import traceback; err_details = traceback.format_exc()
            print(f"ERROR during _run_once: {e}\n{err_details}")
            self._append(self.c_log, f"FATAL ERROR: {repr(e)}\nCheck console.")
            try: self._label(self.status_label, f"RUNTIME ERROR", "#f85149")
            except: pass
        finally:
            self.running = False
            def finalize_btn(): # Ensure button update is thread-safe
                try:
                    if self.run_btn.winfo_exists(): self.run_btn.config(state=tk.NORMAL, text="▶ RUN PROTOCOL", bg="#1f7a1f")
                except tk.TclError: pass
            self.after(0, finalize_btn)

    # ---------------------------
    # Canvas animations
    # ---------------------------
    # ... [ _animate_photons, _animate_packet ] methods ...
    def _animate_photons(self, show_eve=False):
        try:
            # Use tags for safer deletion
            self.q_canvas.delete("photon")
            self.q_canvas.delete("eve")
        except Exception as e:
            print(f"Cleanup error before photon animation: {e}")
        self.photon_objs = [] # Keep this list? Tags might be enough.

        w = self.q_canvas.winfo_width()
        if w <= 10: w = 900 # Fallback width
        h = 170

        photon_count = 14
        spacing = (w - 180) / max(1, photon_count + 1) # Avoid division by zero
        start_offset = 90 # Distance from Alice node edge

        for i in range(photon_count):
            x = start_offset + (i + 1) * spacing # Start after Alice, distribute evenly
            if x < w - start_offset: # Ensure photon starts before Bob node
                try:
                    o = self.q_canvas.create_oval(x-6, h//2-6, x+6, h//2+6, fill="#bc8cff", outline="#fff", width=2, tags="photon")
                    # self.photon_objs.append(o) # Storing ID might be redundant with tags
                except tk.TclError: return # Stop if canvas destroyed

        if show_eve:
            ex, ey = w // 2, h // 2
            try:
                self.q_canvas.create_oval(ex-52, ey-52, ex+52, ey+52, outline="#f85149", width=3, dash=(8,4), tags="eve")
                self.q_canvas.create_text(ex, ey+66, text="👁️ EVE", fill="#f85149", font=("Arial", 11,"bold"), tags="eve")
            except tk.TclError: return # Stop if canvas destroyed

        # Animation parameters
        total_distance = w - 180 # Approx travel distance
        steps = 28 # Number of animation steps
        move_distance = total_distance / max(1, steps)

        def move(step=0):
            # Check conditions to stop animation
            if self._stop_requested or not self.running or step >= steps:
                try:
                    if self.q_canvas.winfo_exists():
                        self.q_canvas.delete("photon")
                        self.q_canvas.delete("eve")
                except tk.TclError: pass
                except Exception as e: print(f"Photon cleanup error: {e}")
                # self.photon_objs = []
                return # Exit animation loop

            try:
                if self.q_canvas.winfo_exists():
                    # Move all items tagged 'photon' or 'eve'
                    items_to_move = self.q_canvas.find_withtag("photon") + self.q_canvas.find_withtag("eve")
                    for item_id in items_to_move:
                        self.q_canvas.move(item_id, move_distance, 0)
                    # Schedule next step
                    self.after(40, lambda: move(step + 1))
                else:
                    print("Photon animation stopped: canvas destroyed.")
            except tk.TclError:
                print("Photon animation stopped: TclError (likely widget destroyed).")
            except Exception as e:
                print(f"Error during photon move step {step}: {e}")
                # Optionally stop animation on error: return

        # Start animation immediately
        move(0)


    def _animate_packet(self, label):
        # Clear previous packet elements using tags
        try:
            if self.c_canvas and self.c_canvas.winfo_exists():
                self.c_canvas.delete("packet")
        except tk.TclError: pass # Ignore if canvas destroyed
        except Exception as e:
            print(f"Cleanup error before packet animation: {e}")
        # self.packet_objs = [] # List might be redundant

        # Define the inner function that will run after a short delay
        # This allows the canvas dimensions to stabilize after potential resizes
        def start_animation_with_width_check():
            try:
                # Check if canvas exists *again* right before using it
                if not hasattr(self, 'c_canvas') or not self.c_canvas or not self.c_canvas.winfo_exists():
                    print("Packet animation cancelled: Canvas destroyed.")
                    return

                w = self.c_canvas.winfo_width()
                h = self.c_canvas.winfo_height()

                # If width/height are still minimal, likely indicates issue. Log and fallback.
                if w <= 10 or h <= 10:
                    print(f"Warning: Classical canvas size invalid ({w}x{h}). Using fallback width for animation.")
                    w = 500 # Use a reasonable fallback width
                    h = 170 # Use fallback height

                mid_y = h / 2
                start_x = 90 # Start position (relative to Alice)
                packet_width = 90 # Width of the packet rectangle

                # Ensure packet creation happens only if canvas is valid
                pkt = self.c_canvas.create_rectangle(start_x, mid_y-22, start_x + packet_width, mid_y+22, fill="#0066ff", outline="#fff", width=3, tags="packet")
                txt = self.c_canvas.create_text(start_x + packet_width/2, mid_y, text=label, fill="white", font=("Arial",10,"bold"), tags="packet")
                # self.packet_objs = [pkt, txt] # Maybe redundant

                # Animation parameters based on calculated width
                end_x_target = w - 90 # Target x for the *center* of Bob's node
                # Calculate where the front edge of the packet should stop (just before Bob's node starts)
                bob_node_start_x = w - 50 - (min(60, w * 0.1) / 2) # Approx start of Bob node rect
                end_pos_packet_front = bob_node_start_x - 5 # Stop 5px before Bob

                total_distance = end_pos_packet_front - start_x # Correct distance front edge travels

                steps = 26 # Number of animation steps
                # Ensure steps > 0 to avoid division by zero
                move_distance = total_distance / max(1, steps) if steps > 0 else 0

                # Check if move distance is reasonable (e.g., positive)
                if move_distance <= 0:
                    # print(f"Warning: Invalid move distance ({move_distance}) for packet animation. StartX={start_x}, EndX={end_pos_packet_front}, Width={w}")
                    # Don't start animation if distance is zero or negative
                    try: self.c_canvas.delete("packet") # Clean up created items
                    except: pass
                    return


                def move(step=0):
                    # Robust check to stop animation
                    if self._stop_requested or not self.running or step >= steps or not hasattr(self, 'c_canvas') or not self.c_canvas or not self.c_canvas.winfo_exists():
                        try:
                            if self.c_canvas and self.c_canvas.winfo_exists():
                                self.c_canvas.delete("packet")
                        except tk.TclError: pass
                        except Exception as e: print(f"Packet cleanup error: {e}")
                        # self.packet_objs = []
                        return # Exit animation loop

                    try:
                        # Move all items tagged 'packet'
                        items_to_move = self.c_canvas.find_withtag("packet")
                        if not items_to_move: # Stop if items were somehow deleted
                            return
                        for item_id in items_to_move:
                            self.c_canvas.move(item_id, move_distance, 0)
                        # Schedule next step
                        self.after(50, lambda s=step+1: move(s)) # Pass next step correctly

                    except tk.TclError:
                        # print("Packet animation stopped: TclError (widget destroyed).")
                        pass
                    except Exception as e:
                        print(f"Error during packet move step {step}: {e}")
                        # Optionally stop animation on error: return

                # Start the move loop
                move(0)

            except tk.TclError:
                print("Packet animation failed: Canvas destroyed before start.")
            except Exception as e:
                print(f"Error starting packet animation: {e}")
                import traceback; traceback.print_exc()

        # Schedule the animation start using after(50, ...) to give canvas more time
        self.after(50, start_animation_with_width_check)


    # ---------------------------
    # UI helpers (thread-safe)
    # ---------------------------
    # ... [ _set, _append, _label, _display_matrix, _set_canvas_led ] ...
    def _set(self, widget, text):
        try:
            if widget.winfo_exists(): # Check if widget exists
                # Ensure widget is a Text or ScrolledText widget before using text widget methods
                if isinstance(widget, (tk.Text, scrolledtext.ScrolledText)):
                    widget.config(state=tk.NORMAL)
                    widget.delete("1.0", tk.END)
                    widget.insert(tk.END, text)
                    widget.config(state=tk.DISABLED)
                elif isinstance(widget, tk.Label): # Handle Labels if used with _set
                    widget.config(text=text)
                # Add handling for other widget types if necessary
        except tk.TclError:
            pass # Ignore error if widget is destroyed during update

    def _append(self, widget, text):
        def do():
            try:
                if widget.winfo_exists() and isinstance(widget, (tk.Text, scrolledtext.ScrolledText)):
                    # Ensure widget is editable before inserting
                    current_state = widget.cget("state")
                    if current_state == tk.DISABLED:
                        widget.config(state=tk.NORMAL)

                    # Append newline if text doesn't end with one, for clarity in logs
                    if text and not text.endswith('\n'):
                        widget.insert(tk.END, text + '\n')
                    else:
                        widget.insert(tk.END, text)

                    widget.see(tk.END) # Scroll to end

                    # Restore original state if it was disabled
                    if current_state == tk.DISABLED:
                        widget.config(state=tk.DISABLED)
            except tk.TclError:
                pass # Ignore error if widget destroyed
            except Exception as e:
                print(f"Error appending to widget: {e}") # Log other potential errors
        # Use 'after' to ensure this runs on the main Tkinter thread
        self.after(0, do)


    def _label(self, label, text, fg=None):
        def do():
            try:
                if label and label.winfo_exists(): # Check if label object exists and widget exists
                    label.config(text=text)
                    if fg:
                        label.config(fg=fg)
            except tk.TclError:
                pass # Ignore error if widget destroyed
        self.after(0, do)

    def _display_matrix(self, widget, bits, bases, measured=None):
        # shows Index / Bits / Bases / Meas / Match (match = same basis)
        # Ensure data exists and has consistent lengths
        if not bits or not bases:
            self._set(widget, " (No data to display) ")
            return

        n = len(bits)
        # Check lengths carefully
        valid_lengths = len(bases) == n and (measured is None or len(measured) == n)

        if not valid_lengths:
            # Provide more specific length info in the error message
            len_bases = len(bases) if bases is not None else 'N/A'
            len_measured = len(measured) if measured is not None else 'N/A'
            self._set(widget, f"Error: Length mismatch (Bits:{n}, Bases:{len_bases}, Measured:{len_measured})")
            return

        show = min(n, 64) # Display up to 64 items

        lines = []
        # Header line - Use fixed-width formatting
        header = "Idx: " + "".join(f"{i:<3}" for i in range(show))
        lines.append(header)
        # Bits line
        bline = "Bit: " + "".join(f" {bits[i]} " for i in range(show))
        lines.append(bline)
        # Bases line (Alice's or Bob's depending on context)
        baseline = "Bas: " + "".join(f" {bases[i]} " for i in range(show))
        lines.append(baseline)

        # If measured data is provided (for Bob's display)
        if measured is not None:
            mline = "Mea: " + "".join(f" {measured[i]} " for i in range(show))
            lines.append(mline)

            # Match line: Compares Bob's basis (passed as 'bases') with Alice's (self.alice_bases)
            matchline = "Mch: "
            # Check alice_bases exists and length matches n
            if hasattr(self, 'alice_bases') and self.alice_bases and len(self.alice_bases) == n:
                try:
                    # Generate match symbols based on comparing Bob's current bases with Alice's stored bases
                    match_symbols = [" ✓ " if bases[i] == self.alice_bases[i] else " ✗ " for i in range(show)]
                    matchline += "".join(match_symbols)
                except IndexError:
                    matchline += " (Error comparing bases) " # Should not happen if lengths are checked
            else:
                # This happens when displaying Alice's matrix initially, or if alice_bases not ready
                matchline += " - " * show # Placeholder when comparison not possible
            lines.append(matchline)

        # Join lines and update the widget
        text_to_display = "\n".join(lines)
        # Add summary info (optional)
        # summary = f"\n(Displaying first {show} of {n} total qubits)"
        # self._set(widget, text_to_display + summary)
        self._set(widget, text_to_display)

    def _set_canvas_led(self, canvas, led_id, color):
        try:
            # Check if canvas exists and if the item ID is valid on that canvas
            if canvas and canvas.winfo_exists():
                # Check if item exists before trying to configure it
                all_items = canvas.find_all() # Get all item IDs
                if led_id in all_items:
                    canvas.itemconfig(led_id, fill=color)
                # else: print(f"Warning: LED item {led_id} not found on canvas {canvas}.") # Optional warning
        except tk.TclError:
            pass # Ignore if canvas or item destroyed
        except Exception as e:
            print(f"Error setting LED color: {e}") # Log other errors


    # ---------------------------
    # Key/copy/save/session/report helpers
    # ---------------------------
    # ... [ copy_key_bin, copy_key_hex, save_key, save_session, load_session, export_report, _export_report_pdf, clear_logs, reset_all, _perform_reset ] ...
    def copy_key_bin(self):
        key = self.key_bin # Use the final amplified key
        if not key:
            messagebox.showinfo("No Key", "No final key established yet.")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(key)
            messagebox.showinfo("Copied", f"Final key ({len(key)} bits, binary) copied.")
        except tk.TclError:
            messagebox.showwarning("Clipboard Error", "Could not access clipboard.")

    def copy_key_hex(self):
        key = self.key_hex # Use the final amplified key's hex representation
        if not key:
            messagebox.showinfo("No Key", "No final key established yet.")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(key)
            messagebox.showinfo("Copied", f"Final key ({len(self.key_bin)} bits, hex) copied.")
        except tk.TclError:
            messagebox.showwarning("Clipboard Error", "Could not access clipboard.")


    def save_key(self):
        key_bin = self.key_bin
        key_hex = self.key_hex
        if not key_bin:
            messagebox.showinfo("No Key", "No final key established.")
            return
        fn = filedialog.asksaveasfilename(
            defaultextension=".key",
            filetypes=[("Key File","*.key"), ("Text File","*.txt"), ("All Files","*.*")],
            title="Save Final Amplified Key"
        )
        if not fn: return
        try:
            with open(fn,"w", encoding='utf-8') as f:
                f.write(f"# QKD-PQC Final Amplified Key\n")
                f.write(f"# Saved: {now_ts()}\n")
                f.write(f"# Key Length: {len(key_bin)} bits\n")
                f.write("# -- Binary Representation --\n")
                # Write binary in chunks for readability if long
                chunk_size = 80
                for i in range(0, len(key_bin), chunk_size):
                    f.write(key_bin[i:i+chunk_size] + "\n")
                f.write("\n# -- Hex Representation --\n")
                f.write(key_hex + "\n")
            messagebox.showinfo("Saved", f"Final key saved to\n{fn}")
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save key file:\n{e}")

    def save_session(self):
        fn = filedialog.asksaveasfilename(defaultextension=".qkd", filetypes=[("QKD Session","*.qkd"),("All","*.*")])
        if not fn: return
        # Capture current state, ensuring boolean vars are Python bools
        data = {
            "timestamp": now_ts(),
            "message": self.message_var.get(),
            "config": {
                "key_length": self.key_length.get(),
                "qber_threshold": self.qber_threshold.get(),
                "eff_threshold": self.eff_threshold.get(),
                "fiber_loss": self.fiber_loss.get(),
                "eve_corruption": self.eve_corruption.get(),
                "pqc_latency": self.pqc_latency.get(),
                "speed": self.speed.get(),
                "seed": self.seed_var.get(),
                "sim_eve": bool(self.sim_eve.get()), # Convert Tk bool to Python bool
                "sim_mitm": bool(self.sim_mitm.get()) # Convert Tk bool to Python bool
            },
            # Save key states
            "key_bin": self.key_bin, # Final amplified key
            "key_hex": self.key_hex,
            "final_key_len": len(self.final_key), # Store length explicitly
            # Save metrics
            "qber": self.qber,
            "efficiency": self.efficiency,
            "entropy_per_symbol": self.entropy_bits_per_symbol,
            # Save logs safely
            "q_log": self.q_log.get("1.0", tk.END).strip(),
            "c_log": self.c_log.get("1.0", tk.END).strip(),
            # Save history if needed (convert deques to lists for JSON)
            "history": {
                "qber": list(self.history_qber),
                "eff": list(self.history_eff),
                "idx": list(self.history_idx)
            }
        }
        try:
            with open(fn, "w", encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            messagebox.showinfo("Saved", f"Session saved to\n{fn}")
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save session file:\n{e}")


    def load_session(self):
        fn = filedialog.askopenfilename(filetypes=[("QKD Session", "*.qkd"),("All","*.*")])
        if not fn: return
        try:
            with open(fn, "r", encoding='utf-8') as f:
                data = json.load(f)

            # Restore config
            self.message_var.set(data.get("message",""))
            cfg = data.get("config",{})
            self.key_length.set(cfg.get("key_length", DEFAULT_KEY_LENGTH))
            self.qber_threshold.set(cfg.get("qber_threshold", DEFAULT_QBER_THRESHOLD))
            self.eff_threshold.set(cfg.get("eff_threshold", DEFAULT_EFF_THRESHOLD))
            self.fiber_loss.set(cfg.get("fiber_loss", DEFAULT_FIBER_LOSS))
            self.eve_corruption.set(cfg.get("eve_corruption", DEFAULT_EVE_CORRUPTION))
            self.pqc_latency.set(cfg.get("pqc_latency", DEFAULT_PQC_LATENCY))
            self.speed.set(cfg.get("speed", DEFAULT_SPEED))
            self.seed_var.set(cfg.get("seed",""))
            self.sim_eve.set(bool(cfg.get("sim_eve", False))) # Ensure bool
            self.sim_mitm.set(bool(cfg.get("sim_mitm", False))) # Ensure bool

            # Restore key state
            self.key_bin = data.get("key_bin","")
            self.key_hex = data.get("key_hex","")
            # Reconstruct final_key if only length was saved, or load if saved
            final_key_len = data.get("final_key_len", 0)
            self.final_key = self.key_bin # Assume key_bin is the final key

            # Restore metrics
            self.qber = data.get("qber",0.0)
            self.efficiency = data.get("efficiency",0.0)
            self.entropy_bits_per_symbol = data.get("entropy_per_symbol", 0.0)

            # Restore logs (add newline for display)
            self._set(self.q_log, data.get("q_log","") + "\n")
            self._set(self.c_log, data.get("c_log","") + "\n")

            # Restore history
            history_data = data.get("history", {})
            self.history_qber = deque(history_data.get("qber", []), maxlen=400)
            self.history_eff = deque(history_data.get("eff", []), maxlen=400)
            self.history_idx = deque(history_data.get("idx", []), maxlen=400)
            if self.history_idx: self.run_id = self.history_idx[-1] # Restore run counter
            else: self.run_id = 0

            # Update UI elements
            qcol = "#56d364" if self.qber <= self.qber_threshold.get() else "#f85149"
            ecol = "#56d364" if self.efficiency >= self.eff_threshold.get() else "#f85149"
            self._label(self.qber_label, f"QBER: {self.qber*100:.2f}%", qcol)
            self._label(self.eff_label, f"Efficiency: {self.efficiency*100:.1f}%", ecol)
            self._label(self.entropy_label, f"Entropy: {self.entropy_bits_per_symbol:.4f} bits/symbol")
            self._update_plots() # Redraw plots with loaded history
            self._draw_static_canvases() # Redraw static elements

            messagebox.showinfo("Loaded", f"Session loaded from\n{fn}")

        except json.JSONDecodeError as e:
            messagebox.showerror("Load Error", f"Invalid session file format:\n{e}")
        except Exception as e:
            messagebox.showerror("Load Error", f"Failed to load session:\n{e}")


    def export_report(self):
        # Decide extension based on reportlab availability
        default_ext = ".pdf" if REPORTLAB_AVAILABLE else ".txt"
        file_types = [("PDF Report","*.pdf"), ("Text Report","*.txt"), ("All Files","*.*")] if REPORTLAB_AVAILABLE else [("Text Report","*.txt"), ("All Files","*.*")]

        fn = filedialog.asksaveasfilename(
            defaultextension=default_ext,
            filetypes=file_types,
            title="Export Simulation Report"
        )
        if not fn: return

        # Force PDF generation if reportlab is available and filename ends with .pdf
        if REPORTLAB_AVAILABLE and fn.lower().endswith(".pdf"):
            try:
                self._export_report_pdf(fn)
                messagebox.showinfo("Saved", f"PDF report saved to\n{fn}")
            except Exception as e:
                messagebox.showerror("PDF Export Error", f"Failed to generate PDF report:\n{e}")
        else:
            # Generate text report otherwise (or if PDF fails)
            if not fn.lower().endswith(".txt"): fn += ".txt" # Ensure .txt extension
            try:
                with open(fn, "w", encoding='utf-8') as f:
                    f.write("="*60 + "\n"); f.write("     QKD-PQC Hybrid Simulation Report\n"); f.write("="*60 + "\n\n")
                    f.write(f"Generated: {now_ts()}\n"); f.write(f"Run ID: {self.run_id} (Last completed run)\n\n")
                    f.write("-- Configuration --\n")
                    f.write(f" Initial Key Length Target: {self.key_length.get()} bits\n"); f.write(f" QBER Threshold: {self.qber_threshold.get()*100:.1f} %\n")
                    f.write(f" Efficiency Threshold: {self.eff_threshold.get()*100:.1f} %\n"); f.write(f" Simulate Eve: {'Yes' if self.sim_eve.get() else 'No'}\n")
                    f.write(f" Simulate MITM: {'Yes' if self.sim_mitm.get() else 'No'}\n\n"); f.write("-- Results --\n")
                    f.write(f" Message: \"{self.message_var.get()}\"\n"); f.write(f" Measured QBER: {self.qber*100:.2f} %\n")
                    f.write(f" Sifting Efficiency: {self.efficiency*100:.1f} %\n"); f.write(f" Final Key Length: {len(self.key_bin)} bits\n")
                    f.write(f" Final Key Entropy: {self.entropy_bits_per_symbol:.4f} bits/symbol\n\n"); f.write("-- Quantum Channel Log --\n")
                    f.write(self.q_log.get("1.0", tk.END).strip() + "\n\n"); f.write("-- Classical Channel Log --\n")
                    f.write(self.c_log.get("1.0", tk.END).strip() + "\n\n"); f.write("="*60 + "\n"); f.write("              End of Report\n"); f.write("="*60 + "\n")
                messagebox.showinfo("Saved", f"Text report saved to\n{fn}")
            except Exception as e: messagebox.showerror("Text Export Error", f"Failed to generate text report:\n{e}")

    def _export_report_pdf(self, fn):
        if not REPORTLAB_AVAILABLE: raise ImportError("ReportLab not found.")

        buf = io.BytesIO()
        try: self._update_plots(); self.fig.savefig(buf, format='png', dpi=150); buf.seek(0)
        except Exception as e: buf.close(); raise RuntimeError(f"Failed save plot: {e}")

        try:
            c = pdfcanvas.Canvas(fn, pagesize=letter); width, height = letter; margin = 50; text_y = height - margin
            c.setFont("Helvetica-Bold", 16); c.drawCentredString(width/2, text_y, "QKD-PQC Hybrid Simulation Report"); text_y -= 25
            c.setFont("Helvetica", 10); c.drawString(margin, text_y, f"Generated: {now_ts()} | Last Run ID: {self.run_id}"); text_y -= 20
            c.drawString(margin, text_y, f"Message: \"{self.message_var.get()}\""); text_y -= 15
            c.drawString(margin, text_y, f"Config: Key Target={self.key_length.get()}, QBER Thr={self.qber_threshold.get()*100:.1f}%, Eff Thr={self.eff_threshold.get()*100:.1f}%"); text_y -= 15
            c.drawString(margin, text_y, f"Results: QBER={self.qber*100:.2f}%, Eff={self.efficiency*100:.1f}%, Final Key={len(self.key_bin)} bits, Entropy={self.entropy_bits_per_symbol:.4f}"); text_y -= 30

            img_width = width - 2 * margin; img_height = 300
            if text_y < margin + img_height: c.showPage(); c.setFont("Helvetica", 10); text_y = height - margin
            c.drawImage(buf, margin, text_y - img_height, width=img_width, height=img_height, preserveAspectRatio=True, anchor='sw')
            text_y -= (img_height + 20)

            def draw_log_section(title, log_text):
                nonlocal text_y, c, margin, height; lines = log_text.strip().splitlines()[-40:]
                if text_y < margin + 30 + len(lines)*10: c.showPage(); text_y = height - margin; c.setFont("Helvetica-Bold", 12); c.drawString(margin, text_y, title + " (cont.)"); text_y -= 15
                else: c.setFont("Helvetica-Bold", 12); c.drawString(margin, text_y, title); text_y -= 15
                c.setFont("Courier", 8); line_height = 10
                for line in lines:
                    if text_y < margin + line_height: c.showPage(); text_y = height - margin; c.setFont("Helvetica-Bold", 12); c.drawString(margin, text_y, title + " (cont.)"); text_y -= 15; c.setFont("Courier", 8)
                    c.drawString(margin + 10, text_y, line[:100]); text_y -= line_height
                text_y -= 15; return text_y

            text_y = draw_log_section("-- Quantum Channel Log --", self.q_log.get("1.0", tk.END))
            text_y = draw_log_section("-- Classical Channel Log --", self.c_log.get("1.0", tk.END))
            c.save()
        finally: buf.close()


    def clear_logs(self):
        self._set(self.q_log, "Quantum channel log cleared.\n")
        self._set(self.c_log, "Classical channel log cleared.\n")
        messagebox.showinfo("Cleared", "Logs have been cleared.")

    def reset_all(self):
        if self.running:
            if messagebox.askyesno("Confirm Reset", "Simulation is running. Stop and reset?"):
                self._stop_requested = True; self.after(100, self._perform_reset)
            else: return
        else: self._perform_reset()

    def _perform_reset(self):
        """Helper function to actually perform the reset actions."""
        self.running = False; self._stop_requested = False
        self.alice_bits=[]; self.alice_bases=[]; self.bob_bases=[]; self.bob_measured=[]
        self.sifted_alice=[]; self.sifted_bob=[]
        self.raw_key_bin=""; self.key_bin=""; self.key_hex=""; self.final_key=""
        self.qber=0.0; self.efficiency=0.0; self.entropy_bits_per_symbol = 0.0
        self._set(self.alice_matrix, "Awaiting quantum state generation..."); self._set(self.bob_matrix, "Awaiting measurement...")
        self._set(self.q_log, "Quantum channel idle...\n"); self._set(self.c_log, "Classical channel idle...\n")
        self._label(self.alice_pqc_label, "PQC: Awaiting..."); self._label(self.bob_pqc_label, "PQC: Awaiting...")
        self._label(self.status_label, "IDLE", "#9fb6c6"); self._label(self.qber_label, "QBER: 0.00%", "#8fe3ff")
        self._label(self.eff_label, "Efficiency: 0.0%", "#b98cff"); self._label(self.entropy_label, "Entropy: 0.0", "#9fb6c6")
        self.qber_pb['value'] = 0; self.eff_pb['value'] = 0
        self.history_qber.clear(); self.history_eff.clear(); self.history_idx.clear()
        self.run_id = 0; self._update_plots(); self._draw_static_canvases()
        def enable_button():
            try:
                if self.run_btn.winfo_exists(): self.run_btn.config(state=tk.NORMAL, text="▶ RUN PROTOCOL", bg="#1f7a1f")
            except tk.TclError: pass
        self.after(0, enable_button)
        print("Simulator reset.")


    # ---------------------------
    # Tutorial overlay
    # ---------------------------
    def show_tutorial(self):
        if hasattr(self, 'tutorial_dlg') and self.tutorial_dlg and self.tutorial_dlg.winfo_exists():
            try: self.tutorial_dlg.lift(); self.tutorial_dlg.focus_force(); return
            except tk.TclError: self._tutorial_overlay_shown = False

        self._tutorial_overlay_shown = True
        self.tutorial_dlg = tk.Toplevel(self); self.tutorial_dlg.title("Quick Demo Guide")
        self.tutorial_dlg.geometry("780x520"); self.tutorial_dlg.configure(bg="#0d1117")

        txt = ( # Condensed text
            "**QKD-PQC Simulator Guide**\n\n"
            "1. **Setup:** Set Message, Key Length, Speed.\n"
            "2. **Run:** Click **▶ RUN PROTOCOL**.\n"
            "3. **Observe:** Channels, Matrices, Logs, Metrics, Plots.\n"
            "4. **Attacks:** Toggle **Eve** (Quantum) or **MITM** (Classical) to see failures.\n"
            "5. **Post-Processing:** Successful runs show Error Correction & Privacy Amplification.\n"
            "6. **OTP Demo:** Final Key encrypts/decrypts the message.\n"
            "7. **Features:** Auto Repeat, Save/Load Session, Export Report.\n---\n"
            f"*PQC:* **{'Real OQS: ' + self.pqc.sig_alg_name if self.pqc.use_oqs else 'Simulated HMAC-SHA256'}**"
        )
        text_frame = tk.Frame(self.tutorial_dlg, bg="#0d1117", padx=10, pady=10); text_frame.pack(fill=tk.BOTH, expand=True)
        st = scrolledtext.ScrolledText(text_frame, wrap=tk.WORD, bg="#161b22", fg="#c9d1d9", font=("Arial", 10), bd=2, relief=tk.SUNKEN, padx=10, pady=10)
        st.pack(fill=tk.BOTH, expand=True); st.insert("1.0", txt)
        st.tag_configure("bold", font=("Arial", 10, "bold"))
        start_idx = "1.0" # Simple bolding for '**'
        while True:
            start_idx = st.search("**", start_idx, stopindex=tk.END, regexp=False);
            if not start_idx: break
            end_idx = st.search("**", f"{start_idx}+2c", stopindex=tk.END, regexp=False)
            if not end_idx: break
            st.tag_add("bold", f"{start_idx}+2c", end_idx); st.delete(end_idx, f"{end_idx}+2c"); st.delete(start_idx, f"{start_idx}+2c")
        st.config(state=tk.DISABLED)

        button_frame = tk.Frame(self.tutorial_dlg, bg="#0d1117", pady=5); button_frame.pack(fill=tk.X)
        close_button = tk.Button(button_frame, text="Close Guide", command=self.tutorial_dlg.destroy, bg="#30363d", fg="#c9d1d9", padx=10, pady=5); close_button.pack()

        def on_close():
            self._tutorial_overlay_shown=False
            try:
                if self.tutorial_dlg and self.tutorial_dlg.winfo_exists(): self.tutorial_dlg.destroy()
            except tk.TclError: pass
        self.tutorial_dlg.protocol("WM_DELETE_WINDOW", on_close)
        self.tutorial_dlg.transient(self); self.tutorial_dlg.grab_set(); self.tutorial_dlg.focus_force()

    # ---------------------------
    # Close
    # ---------------------------
    def safe_close(self):
        if self.running:
            if messagebox.askyesno("Exit Confirmation", "Simulation running. Exit anyway?"):
                self._stop_requested = True; print("Exit requested, stopping..."); self.after(200, self._force_destroy)
            else: return
        else: self._force_destroy()

    def _force_destroy(self):
        print("Destroying main window.")
        self.destroy()

# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    app = QuantumPQCApp()
    app._resize_job = None # Initialize resize job tracker
    def on_resize(event):
        # Trigger redraw only if the main app window is resized
        if event.widget == app:
            if app._resize_job: app.after_cancel(app._resize_job)
            app._resize_job = app.after(250, app._draw_static_canvases) # Debounce redraw
    app.bind("<Configure>", on_resize) # Bind resize event

    app.mainloop() # <<< CORRECT LAST LINE now edit and give