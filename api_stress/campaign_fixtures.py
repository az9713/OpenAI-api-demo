"""Synthetic questions and privacy-safe diagnostics for the credit campaign."""
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from random import Random
import re

from .cases import Case


@dataclass(frozen=True)
class PermitCase(Case):
    source: str

def question(index):
    a,b,c,d=Random(71473+index).sample(range(4,31),4)
    family=index%3
    if family==0:
        stem=(f"An urn contains {a} red, {b} blue and {c} green balls. Draw six without replacement. "
              "Conditional on exactly two green and at least one blue, what is the probability of exactly two red?")
        answer=Fraction(comb(a,2)*comb(b,2),comb(a+b,4)-comb(a,4))
    elif family==1:
        stem=(f"A real qubit has amplitudes proportional to {a} and {b}. Start by applying Hadamard. "
              f"Independently apply X with probabilities {c}/64 and {d}/64, one after the other. "
              "What is the probability of measuring 1?")
        p=Fraction(c,64)+Fraction(d,64)-2*Fraction(c*d,4096)
        answer=((1-p)*(a-b)**2+p*(a+b)**2)/ (2*(a*a+b*b))
    else:
        stem=(f"Three collinear boosts have signed speeds {a}/37, -{b}/43, and {c}/47 in units of c. "
              "What exact signed final speed in units of c does relativistic velocity addition give?")
        x,y,z=Fraction(a,37),-Fraction(b,43),Fraction(c,47)
        u=(x+y)/(1+x*y)
        answer=(u+z)/(1+u*z)
    return Case(f"campaign-{index:05}",stem,str(answer))

def permit_corpus(count=80):
    docs={}
    for i in range(count):
        for year in (2025,2026):
            # Adjacent permits have overlapping vocabulary and nonmonotonic values.
            term=12+(i*37+year%10*13)%90
            docs[f"permit-{i:03}-{year}.txt"]=(
                f"Permit P{i:03}. Effective July 1, {year}. Final permit validity is {term} days. "
                "The validity period starts at issuance. The initial application fee is stated elsewhere. "
                "Retain the evidence file for audit.")
    return docs

def permit_query(index,count=80):
    i=index%count
    recurrence=index//count
    year=2025 if recurrence%3==1 else 2026
    absent=recurrence%3==2
    label="" if absent else f"permit-{i:03}-{year}.txt"
    field="renewal fee in dollars" if absent else "final permit validity in days"
    value="UNKNOWN" if absent else str(12+(i*37+year%10*13)%90)
    return PermitCase(f"permit-query-{index:04}",f"What is the {field} of permit P{i:03} on November 1, {year}?",value,label)

def safe_answer(value):
    """Admit only fixture answer syntax; all other model strings remain private."""
    if not isinstance(value,str):
        return "<omitted>"
    return value if re.fullmatch(r"\s*(?:UNKNOWN|[+-]?\d{1,15}(?:/\d{1,15})?(?:\s+days?)?)\s*",value,re.I) else "<omitted>"

def normalized_permit(value):
    if not isinstance(value,str):
        return None
    m=re.fullmatch(r"\s*(\d{1,15}|UNKNOWN)(?:\s+days?)?\s*",value,re.I)
    return m[1].upper() if m else None
