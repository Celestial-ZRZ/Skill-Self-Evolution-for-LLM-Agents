"""Insert the bibliography for reports/s8/综述报告.tex.

Citations in the .tex use \\cite{key}. This script scans the document,
orders keys by first appearance, and writes a thebibliography block between
%BEGIN-REFS and %END-REFS (replacing %REFERENCES_PLACEHOLDER% on first run).

Run from repository root:
  python -B reports/s8/tools/build_survey_bib.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TEX = ROOT / "reports" / "s8" / "综述报告.tex"

REFS = {
    "yao2023react": "Yao S, et al. ReAct: Synergizing Reasoning and Acting in Language Models. arXiv:2210.03629, 2022（ICLR 2023）.",
    "wei2022cot": "Wei J, et al. Chain-of-Thought Prompting Elicits Reasoning in Large Language Models. arXiv:2201.11903, 2022.",
    "gao2025survey": "Gao H, et al. A Survey of Self-Evolving Agents: What, When, How, and Where to Evolve on the Path to Artificial Super Intelligence. arXiv:2507.21046, 2025（v4 2026；TMLR 2026）.",
    "fang2025survey": "Fang J, et al. A Comprehensive Survey of Self-Evolving AI Agents: A New Paradigm Bridging Foundation Models and Lifelong Agentic Systems. arXiv:2508.07407, 2025.",
    "li2026lifecycle": "Li Y. Dynamic Agent Skills: A Lifecycle Survey and Taxonomy of Evolving Skill Libraries. arXiv:2607.10113, 2026（TMLR 2026）.",
    "zhou2026skillsurvey": "Zhou Y, et al. A Comprehensive Survey on Agent Skills: Taxonomy, Techniques, and Applications. arXiv:2605.07358, 2026.",
    "ding2026evalsurvey": "Ding K, et al. Agent Skill Evaluation and Evolution: Frameworks and Benchmarks. arXiv:2606.11435, 2026.",
    "luo2026storage": "Luo J, et al. From Storage to Experience: A Survey on the Evolution of LLM Agent Memory Mechanisms. arXiv:2605.06716, 2026（ACL 2026 Findings）.",
    "hu2025memory": "Hu Y, et al. Memory in the Age of AI Agents: Forms, Functions and Dynamics. arXiv:2512.13564, 2025.",
    "du2026memory": "Du P. Memory for Autonomous LLM Agents: Mechanisms, Evaluation, and Emerging Frontiers. arXiv:2603.07670, 2026.",
    "zheng2025lifelong": "Zheng J, et al. Lifelong Learning of Large Language Model based Agents: A Roadmap. arXiv:2501.07278, 2025（IEEE TPAMI accepted）.",
    "zheng2024lifelong": "Zheng J, et al. Towards Lifelong Learning of Large Language Models: A Survey. arXiv:2406.06391, 2024.",
    "jiang2024ltm": "Jiang X, et al. Long Term Memory: The Foundation of AI Self-Evolution. arXiv:2410.15665, 2024.",
    "shinn2023reflexion": "Shinn N, et al. Reflexion: Language Agents with Verbal Reinforcement Learning. arXiv:2303.11366, 2023（NeurIPS 2023）.",
    "zhao2023expel": "Zhao A, et al. ExpeL: LLM Agents Are Experiential Learners. arXiv:2308.10144, 2023（AAAI 2024）.",
    "park2023generative": "Park J S, et al. Generative Agents: Interactive Simulacra of Human Behavior. arXiv:2304.03442, 2023.",
    "wang2024awm": "Wang Z Z, et al. Agent Workflow Memory. arXiv:2409.07429, 2024.",
    "suzgun2025dc": "Suzgun M, et al. Dynamic Cheatsheet: Test-Time Learning with Adaptive Memory. arXiv:2504.07952, 2025.",
    "zhang2025ace": "Zhang Q, et al. Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models. arXiv:2510.04618, 2025（ICLR 2026）.",
    "ouyang2025reasoningbank": "Ouyang S, et al. ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory. arXiv:2509.25140, 2025（ICLR 2026）.",
    "wu2025evolver": "Wu R, et al. EvolveR: Self-Evolving LLM Agents through an Experience-Driven Lifecycle. arXiv:2510.16079, 2025（ICML 2026）.",
    "zhou2025memento": "Zhou H, et al. Memento: Fine-tuning LLM Agents without Fine-tuning LLMs. arXiv:2508.16153, 2025.",
    "packer2023memgpt": "Packer C, et al. MemGPT: Towards LLMs as Operating Systems. arXiv:2310.08560, 2023.",
    "xu2025amem": "Xu W, et al. A-MEM: Agentic Memory for LLM Agents. arXiv:2502.12110, 2025（NeurIPS 2025）.",
    "chhikara2025mem0": "Chhikara P, et al. Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory. arXiv:2504.19413, 2025.",
    "zhong2023memorybank": "Zhong W, et al. MemoryBank: Enhancing Large Language Models with Long-Term Memory. arXiv:2305.10250, 2023.",
    "zhang2026usefulmemories": "Zhang D, et al. Useful Memories Become Faulty When Continuously Updated by LLMs. arXiv:2605.12978, 2026.",
    "wang2023voyager": "Wang G, et al. Voyager: An Open-Ended Embodied Agent with Large Language Models. arXiv:2305.16291, 2023（TMLR 2024）.",
    "zheng2025skillweaver": "Zheng B, et al. SkillWeaver: Web Agents can Self-Improve by Discovering and Honing Skills. arXiv:2504.07079, 2025.",
    "li2026skillsbench": "Li X, et al. SkillsBench: Benchmarking How Well Agent Skills Work Across Diverse Tasks. arXiv:2602.12670, 2026.",
    "zhong2026skilllearnbench": "Zhong S, et al. SkillLearnBench: Benchmarking Continual Learning Methods for Agent Skill Generation on Real-World Tasks. arXiv:2604.20087, 2026.",
    "liu2026wild": "Liu Y, et al. How Well Do Agentic Skills Work in the Wild: Benchmarking LLM Skill Usage in Realistic Settings. arXiv:2604.04323, 2026.",
    "zhang2026coevoskills": "Zhang H, et al. CoEvoSkills: Self-Evolving Agent Skills via Co-Evolutionary Verification. arXiv:2604.01687, 2026（COLM accepted）.",
    "zhang2026skillevolver": "Zhang G, et al. SkillEvolver: Skill Learning as a Meta-Skill. arXiv:2605.10500, 2026.",
    "zhang2026ratchet": "Zhang X, et al. Ratchet: How Reliable Must an LLM Judge Be to Retire a Skill? arXiv:2605.22148, 2026.",
    "hu2026selm": "Hu M, et al. SELM: Self-Evolving Library Management for Multi-Skill Agent Optimization. arXiv:2610.24630, 2026.",
    "wei2026skillsmith": "Wei Y, et al. SkillSmith: Co-Evolving Skills and Tools for Self-Improving Agent Systems. arXiv:2606.01314, 2026.",
    "xu2026evolib": "Xu W, et al. Test-Time Learning with an Evolving Library. arXiv:2605.14477, 2026（NeurIPS 2026）.",
    "zhang2026evoagent": "Zhang A, et al. EvoAgent: An Evolvable Agent Framework with Skill Learning and Multi-Agent Delegation. arXiv:2604.20133, 2026.",
    "lin2026muse": "Lin H, et al. MUSE-Autoskill: Self-Evolving Agents via Skill Creation, Memory, Management, and Evaluation. arXiv:2605.27366, 2026.",
    "liu2026vise": "Liu Y, et al. VISE: Verifier-Independent Skill Self-Evolution with Feedback from Tool Implementations. arXiv:2611.32480, 2026.",
    "zweiger2025seal": "Zweiger A, et al. Self-Adapting Language Models. arXiv:2506.10943, 2025.",
    "zhang2025dgm": "Zhang J, et al. Darwin Gödel Machine: Open-Ended Evolution of Self-Improving Agents. arXiv:2505.22954, 2025.",
    "yin2024godel": "Yin X, et al. Gödel Agent: A Self-Referential Agent Framework for Recursive Self-Improvement. arXiv:2410.04444, 2024（ACL 2025 main）.",
    "hu2024adas": "Hu S, et al. Automated Design of Agentic Systems. arXiv:2408.08435, 2024.",
    "robeyns2025sica": "Robeyns M, et al. A Self-Improving Coding Agent. arXiv:2504.15228, 2025.",
    "zelikman2023stop": "Zelikman E, et al. Self-Taught Optimizer (STOP): Recursively Self-Improving Code Generation. arXiv:2310.02304, 2023（COLM 2024）.",
    "zhao2025absolutezero": "Zhao A, et al. Absolute Zero: Reinforced Self-play Reasoning with Zero Data. arXiv:2505.03335, 2025.",
    "huang2025rzero": "Huang C, et al. R-Zero: Self-Evolving Reasoning LLM from Zero Data. arXiv:2508.05004, 2025.",
    "xia2025agent0": "Xia P, et al. Agent0: Unleashing Self-Evolving Agents from Zero Data via Tool-Integrated Reasoning. arXiv:2511.16043, 2025（COLM 2026）.",
    "zhai2025agentevolver": "Zhai Y, et al. AgentEvolver: Towards Efficient Self-Evolving Agent System. arXiv:2511.10395, 2025.",
    "yang2026engram": "Yang R, et al. ENGRAM: From Agent Experience to Weights through Verified Consolidation. arXiv:2611.09472, 2026.",
    "madaan2023selfrefine": "Madaan A, et al. Self-Refine: Iterative Refinement with Self-Feedback. arXiv:2303.17651, 2023.",
    "gou2023critic": "Gou Z, et al. CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing. arXiv:2305.11738, 2023（ICLR 2024）.",
    "huang2023cannot": "Huang J, et al. Large Language Models Cannot Self-Correct Reasoning Yet. arXiv:2310.01798, 2023（ICLR 2024）.",
    "panickssery2024selfpref": "Panickssery A, et al. LLM Evaluators Recognize and Favor Their Own Generations. arXiv:2404.13076, 2024.",
    "zheng2023judge": "Zheng L, et al. Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena. arXiv:2306.05685, 2023（NeurIPS 2023 Datasets and Benchmarks Track）.",
    "yuan2024selfrewarding": "Yuan W, et al. Self-Rewarding Language Models. arXiv:2401.10020, 2024（ICML 2024）.",
    "dhuliawala2023cove": "Dhuliawala S, et al. Chain-of-Verification Reduces Hallucination in Large Language Models. arXiv:2309.11495, 2023.",
    "lightman2023verify": "Lightman H, et al. Let's Verify Step by Step. arXiv:2305.20050, 2023.",
    "bai2022constitutional": "Bai Y, et al. Constitutional AI: Harmlessness from AI Feedback. arXiv:2212.08073, 2022.",
    "yang2023opro": "Yang C, et al. Large Language Models as Optimizers. arXiv:2309.03409, 2023（ICLR 2024）.",
    "yuksekgonul2024textgrad": "Yuksekgonul M, et al. TextGrad: Automatic “Differentiation” via Text. arXiv:2406.07496, 2024.",
    "shridhar2021alfworld": "Shridhar M, et al. ALFWorld: Aligning Text and Embodied Environments for Interactive Learning. arXiv:2010.03768, 2020（ICLR 2021）.",
    "yao2022webshop": "Yao S, et al. WebShop: Towards Scalable Real-World Web Interaction with Grounded Language Agents. arXiv:2207.01206, 2022（NeurIPS 2022）.",
    "wang2022scienceworld": "Wang R, et al. ScienceWorld: Is your Agent Smarter than a 5th Grader? arXiv:2203.07540, 2022（EMNLP 2022）.",
}

BEGIN = "%BEGIN-REFS"
END = "%END-REFS"


def build_block(keys: list[str]) -> str:
    lines = [
        BEGIN,
        r"\begin{thebibliography}{99}",
        r"\footnotesize",
        r"\raggedright",
        r"\setlength{\itemsep}{1pt}",
    ]
    for k in keys:
        entry = REFS[k]
        entry = re.sub(
            r"arXiv:(\d{4}\.\d{4,5})",
            lambda m: rf"\href{{https://arxiv.org/abs/{m.group(1)}}}{{arXiv:{m.group(1)}}}",
            entry,
            count=1,
        )
        lines.append(rf"\bibitem{{{k}}} {entry}")
    lines += [r"\end{thebibliography}", END]
    return "\n".join(lines)


def main() -> None:
    text = TEX.read_text(encoding="utf-8")
    # Strip any existing generated block before scanning citations.
    text = re.sub(rf"\n?{re.escape(BEGIN)}.*?{re.escape(END)}\n?", "\n%REFERENCES_PLACEHOLDER%\n", text, flags=re.S)
    order: list[str] = []
    for group in re.findall(r"\\cite\{([^}]*)\}", text):
        for key in group.split(","):
            key = key.strip()
            if not key:
                continue
            if key not in REFS:
                raise SystemExit(f"unknown cite key: {key}")
            if key not in order:
                order.append(key)
    unused = [k for k in REFS if k not in order]
    block = build_block(order)
    if "%REFERENCES_PLACEHOLDER%" not in text:
        raise SystemExit("placeholder not found")
    text = text.replace("%REFERENCES_PLACEHOLDER%", block)
    TEX.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(order)} bibitems ({len(unused)} entries in REFS are unused)")


if __name__ == "__main__":
    main()
