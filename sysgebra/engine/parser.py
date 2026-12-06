"""Universal symbolic parser for Continuous-Time LTI ODEs and Transfer Functions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

UNICODE_REPLACEMENTS = {
    "τ": "tau",
    "ω": "omega",
    "ζ": "zeta",
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "θ": "theta",
    "λ": "lam",
    "μ": "mu",
    "π": "pi",
    "σ": "sigma",
    "ρ": "rho",
    "φ": "phi",
    "−": "-",
    "–": "-",
    "×": "*",
    "·": "*",
    "÷": "/",
    "²": "^2",
    "³": "^3",
    "⁴": "^4",
    "√": "sqrt",
}

MAX_ORDER = 8


@dataclass
class ParsedSystem:
    """Result of parsing an LTI ODE or Transfer Function."""

    raw_input: str
    input_type: str  # "ode" or "transfer_function"
    parameters: List[str]
    s_symbol: sp.Symbol
    num_sym: sp.Expr
    den_sym: sp.Expr
    tf_sym: sp.Expr
    ode_lhs_sym: Optional[sp.Expr] = None
    ode_rhs_sym: Optional[sp.Expr] = None
    max_y_order: int = 0
    max_x_order: int = 0
    is_proper: bool = True
    constant_offset: sp.Expr = field(default_factory=lambda: sp.Integer(0))
    latex_ode: str = ""
    latex_tf: str = ""


LATEX_GREEK = {
    r"\tau": "tau",
    r"\omega": "omega",
    r"\zeta": "zeta",
    r"\alpha": "alpha",
    r"\beta": "beta",
    r"\gamma": "gamma",
    r"\delta": "delta",
    r"\theta": "theta",
    r"\lambda": "lam",
    r"\mu": "mu",
    r"\pi": "pi",
    r"\sigma": "sigma",
    r"\rho": "rho",
    r"\phi": "phi",
    r"\varepsilon": "eps",
    r"\epsilon": "eps",
}


def _extract_braced(text: str, start_idx: int) -> Tuple[str, int]:
    """Extract content inside {...} starting at start_idx, returning (inner, next_idx)."""
    n = len(text)
    i = start_idx
    while i < n and text[i].isspace():
        i += 1
    if i >= n:
        return "", i
    if text[i] != "{":
        # Single token fallback (e.g., \frac12)
        return text[i], i + 1
    depth = 0
    begin = i + 1
    while i < n:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[begin:i], i + 1
        i += 1
    return text[begin:], n


def _replace_latex_cmd_2args(text: str, cmd: str) -> str:
    """Recursively replace \\frac{a}{b} or \\dfrac{a}{b} with ((a)/(b))."""
    while True:
        idx = text.find(cmd)
        if idx == -1:
            break
        # Ensure cmd is not a prefix of another command
        after_cmd = idx + len(cmd)
        if after_cmd < len(text) and text[after_cmd].isalpha():
            break
        num, next_i = _extract_braced(text, after_cmd)
        den, end_i = _extract_braced(text, next_i)
        num_conv = _replace_latex_cmd_2args(num, cmd)
        den_conv = _replace_latex_cmd_2args(den, cmd)
        replacement = f"(({num_conv})/({den_conv}))"
        text = text[:idx] + replacement + text[end_i:]
    return text


def _replace_latex_sqrt(text: str) -> str:
    """Replace \\sqrt{a} with sqrt(a)."""
    cmd = r"\sqrt"
    while True:
        idx = text.find(cmd)
        if idx == -1:
            break
        inner, end_i = _extract_braced(text, idx + len(cmd))
        inner_conv = _replace_latex_sqrt(inner)
        text = text[:idx] + f"sqrt({inner_conv})" + text[end_i:]
    return text


def _latex_to_math_text(s: str) -> str:
    """Convert raw LaTeX (e.g. from MathLive) into normalized math expression text."""
    # Remove MathLive placeholders, sizing/delimiters, and spacing commands
    s = re.sub(r"\\placeholder\s*\{[^}]*\}", "", s)
    s = re.sub(r"\\(quad|qquad|enspace|displaystyle|textstyle|scriptstyle|,|;|!|:)", " ", s)
    s = re.sub(r"\\(mleft|mright|left|right|bigl|bigr|Bigl|Bigr)\s*\.", "", s)
    s = re.sub(r"\\(mleft|mright|left|right|bigl|bigr|Bigl|Bigr)", "", s)
    s = s.replace(r"\cdot", " * ").replace(r"\times", " * ").replace(r"\div", " / ")
    s = re.sub(r"\\(differentialD|dd)(?![A-Za-z])", "d", s)
    s = re.sub(r"\\(mathrm|operatorname|text|mathit|mathbf)\s*\{([^}]*)\}", r"\2", s)

    # Normalize y(t) and x(t) early so Leibniz derivatives like \frac{d^2 y(t)}{dt^2} match cleanly
    s = re.sub(r"(?<![A-Za-z_])([xy])\s*\(\s*t\s*\)", r" \1", s)

    # Convert \prime exponents from MathLive (e.g. y^{\prime\prime} -> y'')
    s = re.sub(
        r"\^\s*\{((?:\s*\\prime\s*)+)\}",
        lambda m: "'" * m.group(1).count(r"\prime"),
        s,
    )
    s = s.replace(r"\prime", "'")

    # Convert Newton dots: \ddot{y}, \dot{y}, \dddot{y}
    s = re.sub(r"\\dddot\s*\{\s*([xy])\s*\}", r" \1''' ", s)
    s = re.sub(r"\\ddot\s*\{\s*([xy])\s*\}", r" \1'' ", s)
    s = re.sub(r"\\dot\s*\{\s*([xy])\s*\}", r" \1' ", s)

    # Convert Leibniz derivatives: \frac{d^n y}{d t^n} or \frac{dy}{dt}
    s = re.sub(
        r"\\d?frac\s*\{\s*d\s*\^\s*\{?\s*(\d+)\s*\}?\s*([xy])\s*\}\s*\{\s*d\s*t\s*\^\s*\{?\s*\1\s*\}?\s*\}",
        lambda m: f" {m.group(2)}" + "'" * int(m.group(1)) + " ",
        s,
    )
    s = re.sub(
        r"\\d?frac\s*\{\s*d\s*([xy])\s*\}\s*\{\s*d\s*t\s*\}",
        r" \1' ",
        s,
    )

    # Convert \dfrac and \frac recursively
    s = _replace_latex_cmd_2args(s, r"\dfrac")
    s = _replace_latex_cmd_2args(s, r"\frac")
    s = _replace_latex_sqrt(s)

    # Convert Greek LaTeX commands (ensure space separation from neighboring tokens)
    for cmd, name in LATEX_GREEK.items():
        s = re.sub(rf"{re.escape(cmd)}(?![A-Za-z])", f" {name} ", s)

    # Normalize subscripts: \tau_1 or tau_{1} -> tau1; \omega_n or omega_{n} -> omega_n
    s = re.sub(r"\b([A-Za-z]+)\s*_\s*\{\s*(\d+)\s*\}", r"\1\2", s)
    s = re.sub(r"\b([A-Za-z]+)\s*_\s*(\d+)\b", r"\1\2", s)
    s = re.sub(r"\b([A-Za-z]+)\s*_\s*\{\s*([A-Za-z0-9_]+)\s*\}", r"\1_\2", s)
    s = re.sub(r"\b([A-Za-z]+)\s*_\s*([A-Za-z]+)\b", r"\1_\2", s)

    # Convert remaining braces to parentheses and strip any stray backslashes
    s = s.replace("{", "(").replace("}", ")").replace("\\", " ")
    return s


def normalize_math_text(text: str) -> str:
    """Normalize LaTeX, unicode symbols, subscripts, and whitespace."""
    s = text.strip()
    if "\\" in s or "{" in s:
        s = _latex_to_math_text(s)
    for src, dst in UNICODE_REPLACEMENTS.items():
        s = s.replace(src, dst)
    # Replace subscripts like τ₁ -> tau1, τ₂ -> tau2
    sub_map = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
    s = s.translate(sub_map)
    # Replace d^2y/dt^2 or dy/dt style if used
    s = re.sub(r"d\^(\d+)\s*y\s*/\s*dt\^\1", lambda m: "y" + "'" * int(m.group(1)), s)
    s = re.sub(r"dy\s*/\s*dt", "y'", s)
    s = re.sub(r"d\^(\d+)\s*x\s*/\s*dt\^\1", lambda m: "x" + "'" * int(m.group(1)), s)
    s = re.sub(r"dx\s*/\s*dt", "x'", s)
    # Replace y(t) -> y, x(t) -> x
    s = re.sub(r"(?<![A-Za-z_])y\s*\(\s*t\s*\)", " y", s)
    s = re.sub(r"(?<![A-Za-z_])x\s*\(\s*t\s*\)", " x", s)
    # Replace y^(n) -> y'''...
    s = re.sub(r"\by\^\((\d+)\)", lambda m: "y" + "'" * int(m.group(1)), s)
    s = re.sub(r"\bx\^\((\d+)\)", lambda m: "x" + "'" * int(m.group(1)), s)
    return s


def _replace_primes_with_tokens(expr_str: str) -> Tuple[str, Dict[str, Tuple[str, int]]]:
    """Replace y'''.. and y, x'''.. and x with unique derivative tokens."""
    tokens: Dict[str, Tuple[str, int]] = {}

    def _sub_var(var: str, text: str) -> str:
        # Match var followed by 1..MAX_ORDER primes, or bare var (word boundary)
        for order in range(MAX_ORDER, 0, -1):
            primes = "'" * order
            tok = f"__d{var}_{order}__"
            pattern = rf"(?<![A-Za-z_]){var}{re.escape(primes)}"
            if re.search(pattern, text):
                tokens[tok] = (var, order)
                text = re.sub(pattern, f" {tok} ", text)
        # Bare variable (not part of another identifier)
        tok0 = f"__d{var}_0__"
        pattern0 = rf"(?<![A-Za-z_]){var}(?![A-Za-z0-9_])"
        if re.search(pattern0, text):
            tokens[tok0] = (var, 0)
            text = re.sub(pattern0, f" {tok0} ", text)
        return text

    out = _sub_var("y", expr_str)
    out = _sub_var("x", out)
    return out, tokens


def _build_local_dict(extra_names: List[str]) -> Dict[str, sp.Basic]:
    """Build SymPy local_dict ensuring single-letter symbols don't collide with built-ins."""
    local_dict: Dict[str, sp.Basic] = {
        "pi": sp.pi,
        "e": sp.E,
        "E": sp.E,
        "sqrt": sp.sqrt,
        "exp": sp.exp,
        "sin": sp.sin,
        "cos": sp.cos,
        "tan": sp.tan,
    }
    for name in extra_names:
        if name not in local_dict:
            local_dict[name] = sp.Symbol(name, real=True)
    # Prevent single-letter SymPy conflicts like S, N, Q, O, I, C, E
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz":
        if ch not in local_dict and ch not in ("e", "E"):
            local_dict[ch] = sp.Symbol(ch, real=True)
    return local_dict


def _extract_identifiers(text: str) -> List[str]:
    """Extract identifier names in order of first appearance."""
    reserved = {"pi", "e", "E", "sqrt", "exp", "sin", "cos", "tan", "s", "t", "H"}
    seen: List[str] = []
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", text):
        name = m.group(1)
        if name.startswith("__d") and name.endswith("__"):
            continue
        if name in reserved:
            continue
        if name not in seen:
            seen.append(name)
    return seen


def _format_ode_latex(
    y_coeffs: Dict[int, sp.Expr],
    x_coeffs: Dict[int, sp.Expr],
) -> str:
    """Format an ODE nicely in LaTeX using derivative primes or Leibniz notation."""
    def _term_str(coeff: sp.Expr, var: str, order: int) -> Tuple[int, str]:
        if coeff == 0:
            return 0, ""
        c_sim = sp.simplify(coeff)
        if order == 0:
            deriv = f"{var}(t)"
        elif order == 1:
            deriv = f"{var}'(t)"
        elif order == 2:
            deriv = f"{var}''(t)"
        else:
            deriv = rf"\frac{{d^{order} {var}}}{{dt^{order}}}"

        if c_sim == 1:
            return 1, deriv
        if c_sim == -1:
            return -1, deriv
        c_tex = sp.latex(c_sim)
        if c_sim.is_Add:
            c_tex = rf"\left({c_tex}\right)"
        return 1, rf"{c_tex}\,{deriv}"

    def _join_side(coeffs: Dict[int, sp.Expr], var: str) -> str:
        parts: List[str] = []
        for order in sorted(coeffs.keys(), reverse=True):
            sign, term = _term_str(coeffs[order], var, order)
            if not term:
                continue
            if not parts:
                parts.append(f"-{term}" if sign < 0 else term)
            else:
                parts.append(f" - {term}" if sign < 0 else f" + {term}")
        return "".join(parts) if parts else "0"

    lhs = _join_side(y_coeffs, "y")
    rhs = _join_side(x_coeffs, "x")
    return f"{lhs} = {rhs}"


def parse_lti_input(raw_input: str) -> ParsedSystem:
    """Parse an arbitrary LTI ODE or Transfer Function into a ParsedSystem."""
    if not raw_input or not raw_input.strip():
        raise ValueError("Input equation cannot be empty.")

    norm = normalize_math_text(raw_input)
    s_sym = sp.Symbol("s")

    # Detect Transfer Function mode: explicit H(s)=... or expression in 's' without y/x/'
    is_tf = False
    tf_body = norm
    if re.match(r"^\s*H\s*\(\s*s\s*\)\s*=", norm, flags=re.IGNORECASE):
        is_tf = True
        tf_body = re.split(r"=", norm, maxsplit=1)[1].strip()
    elif "=" not in norm and "'" not in norm and not re.search(r"\b[xy]\b", norm):
        is_tf = True

    if is_tf:
        ids = _extract_identifiers(tf_body)
        local_dict = _build_local_dict(ids)
        local_dict["s"] = s_sym
        try:
            tf_expr = parse_expr(tf_body, local_dict=local_dict, transformations=TRANSFORMATIONS)
        except Exception as exc:
            raise ValueError(f"Could not parse transfer function: {exc}") from exc

        tf_expr = sp.together(tf_expr)
        num_sym, den_sym = sp.fraction(tf_expr)
        num_sym = sp.expand(num_sym)
        den_sym = sp.expand(den_sym)

        try:
            num_poly = sp.Poly(num_sym, s_sym)
            den_poly = sp.Poly(den_sym, s_sym)
        except Exception as exc:
            raise ValueError(
                f"Transfer function must be a rational polynomial in s: {exc}"
            ) from exc

        deg_num = num_poly.degree()
        deg_den = den_poly.degree()
        if deg_den < 0 or den_sym == 0:
            raise ValueError("Denominator of H(s) cannot be zero.")

        y_coeffs = {deg_den - i: c for i, c in enumerate(den_poly.all_coeffs()) if c != 0}
        x_coeffs = {deg_num - i: c for i, c in enumerate(num_poly.all_coeffs()) if c != 0}
        params = [p for p in ids if p in [str(sym) for sym in tf_expr.free_symbols]]
        # Include any declared ids that might have cancelled or remain in order
        for sym in sorted(tf_expr.free_symbols, key=lambda z: str(z)):
            if str(sym) != "s" and str(sym) not in params:
                params.append(str(sym))

        return ParsedSystem(
            raw_input=raw_input,
            input_type="transfer_function",
            parameters=params,
            s_symbol=s_sym,
            num_sym=num_sym,
            den_sym=den_sym,
            tf_sym=num_sym / den_sym,
            max_y_order=deg_den,
            max_x_order=max(0, deg_num),
            is_proper=deg_num <= deg_den,
            latex_ode=_format_ode_latex(y_coeffs, x_coeffs),
            latex_tf=rf"H(s) = \frac{{{sp.latex(num_sym)}}}{{{sp.latex(den_sym)}}}",
        )

    # ODE Mode
    if "=" not in norm:
        raise ValueError("Differential equation must contain '=' (e.g., tau*y' + y = x).")

    sides = norm.split("=")
    if len(sides) != 2:
        raise ValueError("Differential equation must have exactly one '=' sign.")

    lhs_raw, rhs_raw = sides[0].strip(), sides[1].strip()
    if not lhs_raw or not rhs_raw:
        raise ValueError("Both sides of the differential equation must be non-empty.")

    lhs_tok, tokens_l = _replace_primes_with_tokens(lhs_raw)
    rhs_tok, tokens_r = _replace_primes_with_tokens(rhs_raw)
    all_tokens = {**tokens_l, **tokens_r}

    if not any(v[0] == "y" for v in all_tokens.values()):
        raise ValueError("Differential equation must contain output variable y (or y', y'').")

    ids = _extract_identifiers(lhs_tok + " " + rhs_tok)
    local_dict = _build_local_dict(ids)
    for tok in all_tokens:
        local_dict[tok] = sp.Symbol(tok)

    try:
        lhs_expr = parse_expr(lhs_tok, local_dict=local_dict, transformations=TRANSFORMATIONS)
        rhs_expr = parse_expr(rhs_tok, local_dict=local_dict, transformations=TRANSFORMATIONS)
    except Exception as exc:
        raise ValueError(f"Syntax error in differential equation: {exc}") from exc

    diff_expr = sp.expand(lhs_expr - rhs_expr)
    tok_syms = [local_dict[t] for t in all_tokens]

    # Verify linearity in all y^(k) and x^(m)
    for sym1 in tok_syms:
        if sp.diff(diff_expr, sym1, 2) != 0:
            raise ValueError(
                "Equation is nonlinear (contains powers or nonlinear functions of y or x)."
            )
        for sym2 in tok_syms:
            if sym1 != sym2 and sp.diff(sp.diff(diff_expr, sym1), sym2) != 0:
                raise ValueError(
                    "Equation is nonlinear (contains cross-products between y/x derivatives)."
                )

    y_coeffs: Dict[int, sp.Expr] = {}
    x_coeffs: Dict[int, sp.Expr] = {}
    rem = diff_expr
    for tok, (var, order) in all_tokens.items():
        sym = local_dict[tok]
        coeff = sp.simplify(sp.diff(diff_expr, sym))
        if coeff != 0:
            if var == "y":
                y_coeffs[order] = coeff
            else:
                # LHS - RHS = 0 => sum a_k y^(k) - sum b_m x^(m) = 0 => b_m = -coeff
                x_coeffs[order] = -coeff
        rem = sp.simplify(rem - coeff * sym)

    # Normalize sign if leading y coefficient is purely negative (e.g. -y' - y = -x)
    max_y = max(y_coeffs.keys()) if y_coeffs else 0
    max_x = max(x_coeffs.keys()) if x_coeffs else 0

    if not y_coeffs:
        raise ValueError("Output variable y has zero coefficients.")

    den_sym = sp.Integer(0)
    for order, coeff in y_coeffs.items():
        den_sym += coeff * (s_sym ** order)

    num_sym = sp.Integer(0)
    for order, coeff in x_coeffs.items():
        num_sym += coeff * (s_sym ** order)

    den_sym = sp.expand(den_sym)
    num_sym = sp.expand(num_sym)

    # Collect parameter names in order of appearance
    free_names = {str(sym) for sym in (den_sym.free_symbols | num_sym.free_symbols)} - {"s"}
    params = [p for p in ids if p in free_names]
    for p in sorted(free_names):
        if p not in params:
            params.append(p)

    return ParsedSystem(
        raw_input=raw_input,
        input_type="ode",
        parameters=params,
        s_symbol=s_sym,
        num_sym=num_sym,
        den_sym=den_sym,
        tf_sym=num_sym / den_sym,
        ode_lhs_sym=lhs_expr,
        ode_rhs_sym=rhs_expr,
        max_y_order=max_y,
        max_x_order=max_x,
        is_proper=max_x <= max_y,
        constant_offset=rem,
        latex_ode=_format_ode_latex(y_coeffs, x_coeffs),
        latex_tf=rf"H(s) = \frac{{{sp.latex(num_sym)}}}{{{sp.latex(den_sym)}}}",
    )
