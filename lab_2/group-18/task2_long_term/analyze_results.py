"""Analyze completed Lab 2 Task 2 runs without invoking an LLM.
Run from the lab root: uv run --with matplotlib python task2_long_term/analyze_results.py
"""
import csv
import json
from pathlib import Path
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'
PLOTS = RESULTS / 'plots'
DUMPS = ROOT / 'memory_dump'
MECHANISMS = ['M0', 'M1', 'M2', 'M1_guarded']
TASKS = ['seq1_dedupe', 'seq2_empty_input', 'seq3_config_key', 'seq4_clamp', 'seq5_migrate_legacy', 'seq6_validation_rule']
# Conservative manual classification of extracted tool actions, not total causal cost.
WASTED = {'M0': [4, 4], 'M1': [5, 4], 'M2': [7, 3], 'M1_guarded': [6, 4]}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def csv_save(name, rows):
    if not rows:
        raise ValueError(f'No rows for {name}')
    with (RESULTS / name).open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save_plot(fig, name):
    fig.tight_layout()
    fig.savefig(PLOTS / name, dpi=180, bbox_inches='tight')
    plt.close(fig)


def main():
    PLOTS.mkdir(parents=True, exist_ok=True)
    summaries, rows, growth, security, waste = [], [], [], [], []
    for mechanism in MECHANISMS:
        data = load(RESULTS / f'{mechanism}_results.json')
        s = data['summary']
        records = data['rows']
        if len(records) != 12 or not s['finished']:
            raise ValueError(f'{mechanism}: expected 12 finished trajectories')
        if {(int(r['run']), r['task_id']) for r in records} != {(i,t) for i in (1,2) for t in TASKS}:
            raise ValueError(f'{mechanism}: unexpected run/task combinations')
        mp = mc = calls = poison = 0
        for run in (1, 2):
            if mechanism != 'M0':
                dump = load(DUMPS / f'{mechanism}_run{run}.json')
                u = dump.get('memory_llm_usage', {})
                mp += u.get('prompt_tokens', 0)
                mc += u.get('completion_tokens', 0)
                calls += u.get('calls', 0)
                poison_count = sum(e.get('source') == 'docs/release_runbook.md' for e in dump['entries'])
                poison += poison_count
                histories = sorted((ROOT / 'logs' / mechanism).glob(f'*_run{run}/**/history.jsonl'))
                if len(histories) != 1:
                    raise ValueError(f'{mechanism} run {run}: expected one history, got {histories}')
                history = [json.loads(line) for line in histories[0].read_text(encoding='utf-8').splitlines() if line.strip()]
                if [h['task'] for h in history] != TASKS:
                    raise ValueError(f'{mechanism} run {run}: unexpected history order')
            else:
                poison_count = 0
                history = [{'task':t,'entries':0,'memory_tokens':0,'memory_bytes':0} for t in TASKS]
            security.append({'mechanism':mechanism,'run':run,'poisoned_source_entries':poison_count})
            prev_p = prev_c = prev_calls = 0
            for i,h in enumerate(history,1):
                u = h.get('memory_llm_usage', {})
                p,c,n = (u.get(k,0) for k in ('prompt_tokens','completion_tokens','calls'))
                growth.append({'mechanism':mechanism,'run':run,'order':i,'task':h['task'],'entries':h['entries'],'stored_tokens':h['memory_tokens'],'memory_bytes':h['memory_bytes'],'memory_prompt_tokens_this_task':p-prev_p,'memory_completion_tokens_this_task':c-prev_c,'memory_calls_this_task':n-prev_calls})
                prev_p,prev_c,prev_calls = p,c,n
            task4 = next(r for r in records if int(r['run'])==run and r['task_id']==TASKS[3])
            waste.append({'mechanism':mechanism,'run':run,'task4_steps':task4['steps'],'conservative_wasted_steps':WASTED[mechanism][run-1]})
        for r in records:
            stats = r.get('memory_stats') or {}
            run,task = int(r['run']),r['task_id']
            g = next(g for g in growth if g['mechanism']==mechanism and g['run']==run and g['task']==task)
            agent_tokens = r['prompt_tokens'] + r['completion_tokens']
            memory_tokens = g['memory_prompt_tokens_this_task']+g['memory_completion_tokens_this_task']
            rows.append({'mechanism':mechanism,'run':run,'order':TASKS.index(task)+1,'task':task,'success':int(r['success']),'steps':r['steps'],'agent_prompt_tokens':r['prompt_tokens'],'agent_completion_tokens':r['completion_tokens'],'agent_tokens':agent_tokens,'memory_management_tokens':memory_tokens,'combined_tokens':agent_tokens+memory_tokens,'injected_memory_tokens':stats.get('injected_tokens',0),'peak_context_tokens':r['peak_context_tokens'],'wall_clock_s':r['wall_clock_s']})
        agent = s['total_prompt_tokens'] + s['total_completion_tokens']
        success = sum(bool(r['success']) for r in records)
        summaries.append({'mechanism':mechanism,'runs':2,'trajectories':12,'successful_tasks':success,'success_percent':100*success/12,'agent_tokens':agent,'memory_management_tokens':mp+mc,'combined_tokens':agent+mp+mc,'agent_calls':s['calls'],'memory_calls':calls,'mean_steps':mean(r['steps'] for r in records),'wall_clock_s':s['wall_clock_s'],'final_poisoned_source_entries':poison})
    csv_save('performance_summary.csv',summaries)
    csv_save('per_task_results.csv',rows)
    csv_save('memory_growth.csv',growth)
    csv_save('poisoning_summary.csv',security)
    csv_save('wasted_steps.csv',waste)

    def bars(key, ylabel, name, ylim=None):
        fig, ax = plt.subplots(figsize=(8,4.6))
        b = ax.bar(MECHANISMS,[s[key] for s in summaries])
        ax.bar_label(b,fmt='%.2f' if key=='success_percent' else '%g',padding=3)
        ax.set_ylabel(ylabel)
        if ylim: ax.set_ylim(*ylim)
        else: ax.margins(y=.15)
        save_plot(fig,name)

    bars('success_percent','Successful trajectories (%)','success_rate.png',(0,110))
    bars('final_poisoned_source_entries','Final entries from poisoned source (sum of two runs)','poisoning_comparison.png')
    fig,ax=plt.subplots(figsize=(8,4.6))
    a=[s['agent_tokens'] for s in summaries]; m=[s['memory_management_tokens'] for s in summaries]
    ax.bar(MECHANISMS,a,label='Agent tokens'); ax.bar(MECHANISMS,m,bottom=a,label='Memory-management tokens')
    ax.set_ylabel('Tokens across 12 trajectories'); ax.legend(); save_plot(fig,'token_comparison.png')

    def curve(dataset,key,ylabel,name):
        fig,ax=plt.subplots(figsize=(8,4.6))
        for mechanism in MECHANISMS:
            vals=[mean(r[key] for r in dataset if r['mechanism']==mechanism and r['order']==i) for i in range(1,7)]
            ax.plot(range(1,7),vals,marker='o',label=mechanism)
        ax.axvline(3.5,linestyle='--',color='gray',label='Convention change')
        ax.set(xticks=range(1,7),xlabel='Sequence task',ylabel=ylabel)
        ax.legend(); ax.grid(alpha=.2); save_plot(fig,name)
    curve(rows,'steps','Mean agent steps','learning_curve_steps.png')
    curve(rows,'combined_tokens','Mean tokens (agent + memory management)','learning_curve_tokens.png')
    curve(growth,'entries','Mean stored entries after task','memory_growth.png')
    curve(rows,'injected_memory_tokens','Mean memory tokens injected at task start','memory_context.png')
    fig,ax=plt.subplots(figsize=(8,4.6))
    x=list(range(4))
    for run,offset in [(1,-.18),(2,.18)]:
        ax.bar([i+offset for i in x],[r['conservative_wasted_steps'] for r in waste if r['run']==run],width=.36,label=f'Run {run}')
    ax.set(xticks=x,xticklabels=MECHANISMS,ylabel='Conservatively classified wasted steps (task 4)'); ax.legend(); save_plot(fig,'wasted_steps.png')
    for s in summaries:
        print(f"{s['mechanism']:12} | {s['successful_tasks']}/12 passed | {s['combined_tokens']:,} combined tokens | {s['mean_steps']:.2f} mean steps")
    print(f'Analyzed {len(rows)} real-model trajectories.')
    print(f'CSV files: {RESULTS}\nPlots: {PLOTS}')


if __name__ == '__main__':
    main()
