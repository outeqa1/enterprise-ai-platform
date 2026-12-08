type Example = {
  icon: string
  en: [string, string]
  ru: [string, string]
}

const examples: Record<'chat' | 'rag' | 'classification' | 'agents', Example[]> = {
  chat: [
    { icon: '◇', en: ['Identity verification', 'What does multifactor authentication mean?'], ru: ['Проверка личности', 'Что означает многофакторная аутентификация?'] },
  ],
  rag: [
    { icon: '☼', en: ['Annual leave', 'How many paid vacation days are available?'], ru: ['Ежегодный отпуск', 'Сколько дней оплачиваемого отпуска положено сотруднику?'] },
    { icon: '✓', en: ['Purchase approval', 'What approvals are required for a $30,000 purchase?'], ru: ['Согласование закупки', 'Какие согласования требуются для закупки на 30 000 долларов?'] },
    { icon: '▥', en: ['Project budget', 'What is the Project Atlas budget?'], ru: ['Бюджет проекта', 'Каков бюджет проекта Atlas?'] },
  ],
  classification: [
    { icon: '▤', en: ['Invoice processing', 'The finance team approved the invoice payment.'], ru: ['Кадровые документы', 'Сотрудник подал заявку на отпуск руководителю.'] },
  ],
  agents: [
    { icon: '#', en: ['Word count', 'Count words: "one two three"'], ru: ['Подсчёт слов', 'Посчитай слова: «один два три»'] },
  ],
}

type Props = { section: keyof typeof examples; ru: boolean; busy: boolean; onSelect: (text: string) => void }

export default function DemoExamples({ section, ru, busy, onSelect }: Props) {
  return <details className="orion-block orion-examples" open>
    <summary>
      <strong>{ru ? 'Попробуйте на примере' : 'Try an example'}</strong>
      <small>{ru ? 'Демосреда Orion Technologies' : 'Orion Technologies demo workspace'}</small>
    </summary>
    <div className="orion-cards">
      {examples[section].map(example => {
        const [title, prompt] = ru ? example.ru : example.en
        return <button type="button" key={title} disabled={busy} onClick={() => onSelect(prompt)}>
          <span aria-hidden="true">{example.icon}</span>
          <span><strong>{title}</strong><small>{prompt}</small></span>
        </button>
      })}
    </div>
  </details>
}
